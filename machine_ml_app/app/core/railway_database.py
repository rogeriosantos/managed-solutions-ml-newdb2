from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
import pandas as pd
from typing import List, Dict, Any, Optional
from datetime import datetime
import logging
from app.core.config import settings

logger = logging.getLogger(__name__)


class RailwayDBConnection:

    def __init__(self):
        self.connection_string = self._build_connection_string()
        self.engine = None
        self.SessionLocal = None
        self._connect()

    def _build_connection_string(self) -> str:
        """Build MySQL connection string for Railway database"""
        return (
            f"mysql+pymysql://{settings.RAILWAY_DB_USER}:{settings.RAILWAY_DB_PASSWORD}"
            f"@{settings.RAILWAY_DB_HOST}:{settings.RAILWAY_DB_PORT}/{settings.RAILWAY_DB_NAME}"
        )

    def _connect(self):
        """Establish connection to Railway MySQL database"""
        try:
            self.engine = create_engine(
                self.connection_string,
                pool_pre_ping=True,
                pool_recycle=3600,
                echo=False,
            )

            # Test connection
            with self.engine.connect() as conn:
                result = conn.execute(text("SELECT 1"))
                logger.info("Successfully connected to Railway MySQL database")

            self.SessionLocal = sessionmaker(
                autocommit=False, autoflush=False, bind=self.engine
            )

        except Exception as e:
            logger.error(f"Failed to connect to Railway database: {str(e)}")
            raise

    def get_tables(self) -> List[str]:
        """Get list of all tables in the database"""
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text("SHOW TABLES"))
                tables = [row[0] for row in result]
                return tables
        except Exception as e:
            logger.error(f"Error fetching tables: {str(e)}")
            return []

    def get_table_schema(self, table_name: str) -> List[Dict[str, Any]]:
        """Get schema information for a specific table"""
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text(f"DESCRIBE {table_name}"))
                columns = []
                for row in result:
                    columns.append(
                        {
                            "column_name": row[0],
                            "data_type": row[1],
                            "nullable": row[2],
                            "key": row[3],
                            "default": row[4],
                            "extra": row[5],
                        }
                    )
                return columns
        except Exception as e:
            logger.error(f"Error fetching schema for table {table_name}: {str(e)}")
            return []

    def query_data(self, query: str, params: Dict[str, Any] = None) -> pd.DataFrame:
        """Execute a query and return results as pandas DataFrame"""
        try:
            with self.engine.connect() as conn:
                if params:
                    result = conn.execute(text(query), params)
                else:
                    result = conn.execute(text(query))

                df = pd.DataFrame(result.fetchall(), columns=result.keys())
                return df
        except Exception as e:
            logger.error(f"Error executing query: {str(e)}")
            return pd.DataFrame()

    def get_cimco_downtime_data(
        self,
        machine_name: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 10000,
    ) -> pd.DataFrame:
        """
        Fetch data from the joblog_ob table
        """

        # Base query using joblog_ob table
        base_query = """
        SELECT 
            *
        FROM joblog_ob
        WHERE 1=1
        """

        # Build WHERE conditions
        conditions = []
        params = {}

        if machine_name:
            conditions.append("AND machine = :machine_name")
            params["machine_name"] = machine_name

        if start_date:
            conditions.append("AND StartTime >= :start_date")
            params["start_date"] = start_date

        if end_date:
            conditions.append("AND EndTime <= :end_date")
            params["end_date"] = end_date

        # Combine query
        full_query = (
            base_query
            + " "
            + " ".join(conditions)
            + f" ORDER BY StartTime DESC LIMIT {limit}"
        )

        logger.info(f"Executing query: {full_query}")
        logger.info(f"Parameters: {params}")

        return self.query_data(full_query, params)

    def get_machine_list(self) -> pd.DataFrame:
        """Get list of all machines from joblog_ob table"""
        query = """
        SELECT 
            DISTINCT machine,
            COUNT(*) as job_count,
            MIN(StartTime) as first_job_date,
            MAX(EndTime) as last_job_date
        FROM joblog_ob
        WHERE machine IS NOT NULL
        GROUP BY machine
        ORDER BY machine
        """

        return self.query_data(query)

    def get_joblog_data(
        self,
        machine_name: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 10000,
    ) -> pd.DataFrame:
        """
        Get all data from joblog_ob table - this is the main data source
        """
        return self.get_cimco_downtime_data(machine_name, start_date, end_date, limit)

    def get_joblog_columns(self) -> List[str]:
        """Get all column names from joblog_ob table"""
        try:
            schema = self.get_table_schema("joblog_ob")
            return [col["column_name"] for col in schema]
        except Exception as e:
            logger.error(f"Error getting joblog_ob columns: {str(e)}")
            return []

    def sync_machines_to_local(self, local_db_session) -> int:
        """Sync machine data from Railway joblog_ob table to local database"""
        from app.models.database import Machine
        from app.crud.machine import create_machine, get_machine_by_name
        from app.schemas.machine import MachineCreate

        try:
            # Get machines from Railway joblog_ob table
            railway_machines = self.get_machine_list()

            if railway_machines.empty:
                logger.warning("No machines found in Railway joblog_ob table")
                return 0

            synced_count = 0

            for _, row in railway_machines.iterrows():
                machine_name = row[
                    "machine"
                ]  # Use the actual machine name from joblog_ob

                # Check if machine already exists in local database
                existing_machine = get_machine_by_name(local_db_session, machine_name)

                if not existing_machine:
                    # Create new machine in local database
                    machine_data = MachineCreate(
                        name=machine_name,
                        machine_type="CNC",  # Default type
                        location="Unknown",  # Default location
                    )

                    create_machine(local_db_session, machine_data)
                    synced_count += 1
                    logger.info(f"Synced machine: {machine_name}")

            return synced_count

        except Exception as e:
            logger.error(f"Error syncing machines: {str(e)}")
            return 0

    def sync_downtime_data_to_local(
        self, local_db_session, days_back: int = 30, batch_size: int = 1000
    ) -> int:
        """Sync data from Railway joblog_ob table to local database"""
        from app.crud.machine import create_downtime_record, get_machine_by_name
        from app.schemas.machine import DowntimeDataCreate
        from datetime import datetime, timedelta

        try:
            # Get recent data from joblog_ob
            start_date = datetime.utcnow() - timedelta(days=days_back)
            railway_data = self.get_cimco_downtime_data(
                machine_name=None,  # Get data for all machines
                start_date=start_date,
                limit=50000,  # Set a high limit to get all data within date range
            )

            if railway_data.empty:
                logger.warning("No data found in Railway joblog_ob table")
                return 0

            # Filter out open jobs (jobs where EndTime is 1969-12-31 which means still running)
            initial_count = len(railway_data)
            if "EndTime" in railway_data.columns:
                # Convert EndTime to string and filter out records where EndTime indicates the job is still open
                endtime_str = railway_data["EndTime"].astype(str)
                railway_data = railway_data[
                    (endtime_str != "1969-12-31 16:00:00")
                    & (~endtime_str.str.startswith("1969-12-31"))
                ].copy()
                logger.info(
                    f"Filtered out open jobs: {initial_count} -> {len(railway_data)} records"
                )

            if railway_data.empty:
                logger.warning("No completed jobs found after filtering out open jobs")
                return 0

            synced_count = 0
            errors = []

            logger.info(f"Found {len(railway_data)} records to sync from joblog_ob")
            logger.info(f"Available columns: {list(railway_data.columns)}")

            # Process data in batches
            for i in range(0, len(railway_data), batch_size):
                batch = railway_data.iloc[i : i + batch_size]

                for _, row in batch.iterrows():
                    try:
                        # Extract machine name from joblog_ob
                        machine_name = row.get("machine")
                        if not machine_name or pd.isna(machine_name):
                            continue

                        # Extract job information if available
                        job_id = row.get("JobNumber")

                        # Extract operator ID from EmpID column and convert to integer
                        operator_id = None
                        emp_id_str = row.get("EmpID")
                        if emp_id_str and not pd.isna(emp_id_str):
                            try:
                                # Convert "Emp00027" -> 27
                                numeric_part = (
                                    str(emp_id_str).replace("Emp", "").lstrip("0")
                                )
                                if (
                                    numeric_part
                                ):  # Make sure we have something left after stripping
                                    operator_id = int(numeric_part)
                                else:
                                    operator_id = 0  # If all zeros, use 0
                            except (ValueError, AttributeError):
                                logger.warning(f"Could not parse EmpID: {emp_id_str}")
                                operator_id = None

                        # Extract timing data using exact column names from joblog_ob
                        setup_time = self._safe_get_time_value(row, ["SetupTime"])
                        waiting_setup_time = self._safe_get_time_value(
                            row, ["WaitingSetupTime"]
                        )
                        not_feeding_time = self._safe_get_time_value(
                            row, ["NotFeedingTime"]
                        )
                        adjustment_time = self._safe_get_time_value(
                            row, ["AdjustmentTime"]
                        )
                        dressing_time = self._safe_get_time_value(row, ["DressingTime"])
                        tooling_time = self._safe_get_time_value(row, ["ToolingTime"])
                        engineering_time = self._safe_get_time_value(
                            row, ["EngineeringTime"]
                        )
                        maintenance_time = self._safe_get_time_value(
                            row, ["MaintenanceTime"]
                        )
                        buy_in_time = self._safe_get_time_value(row, ["BuyInTime"])
                        break_shift_change_time = self._safe_get_time_value(
                            row, ["BreakShiftChangeTime"]
                        )
                        idle_time = self._safe_get_time_value(row, ["IdleTime"])

                        # Get timestamp from StartTime
                        timestamp = row.get("StartTime")
                        if isinstance(timestamp, str):
                            timestamp = pd.to_datetime(timestamp)

                        # We need to find the machine_id from the machine name in local DB
                        # For now, we'll use a simple mapping or create if needed
                        machine_id = self._get_or_create_machine_id(
                            local_db_session, machine_name
                        )

                        if not machine_id:
                            continue  # Skip if we can't get/create machine_id

                        # Create downtime record
                        downtime_data = DowntimeDataCreate(
                            machine_id=int(machine_id),
                            job_id=str(job_id) if job_id else None,
                            operator_id=operator_id,  # Already converted above
                            setup_time=setup_time,
                            waiting_setup_time=waiting_setup_time,
                            not_feeding_time=not_feeding_time,
                            adjustment_time=adjustment_time,
                            dressing_time=dressing_time,
                            tooling_time=tooling_time,
                            engineering_time=engineering_time,
                            maintenance_time=maintenance_time,
                            buy_in_time=buy_in_time,
                            break_shift_change_time=break_shift_change_time,
                            idle_time=idle_time,
                            timestamp=timestamp,
                        )

                        create_downtime_record(local_db_session, downtime_data)
                        synced_count += 1

                        # Log successful sync for first few records
                        if synced_count <= 3:
                            logger.info(
                                f"Successfully synced record {synced_count}: Machine {machine_name}, Job {job_id}"
                            )

                    except Exception as e:
                        errors.append(f"Row error: {str(e)}")
                        if len(errors) < 10:  # Only log first 10 errors
                            logger.error(
                                f"Error processing row for machine {machine_name}: {str(e)}"
                            )
                            logger.error(
                                f"Row data: job_id={job_id}, operator_id={operator_id}, setup_time={setup_time}"
                            )

                # Commit batch
                local_db_session.commit()
                logger.info(
                    f"Processed batch {i//batch_size + 1}, synced {synced_count} records so far"
                )

            if errors:
                logger.warning(f"Encountered {len(errors)} errors during sync")

            return synced_count

        except Exception as e:
            logger.error(f"Error syncing data from joblog_ob: {str(e)}")
            local_db_session.rollback()
            return 0

    def _safe_get_time_value(self, row, possible_columns):
        """Safely extract time value from row, trying multiple column names"""
        for col in possible_columns:
            if col in row:
                value = row[col]
                if value is not None and not pd.isna(value):
                    try:
                        return int(float(value))
                    except (ValueError, TypeError):
                        continue
        return 0

    def test_connection(self) -> Dict[str, Any]:
        """Test the database connection and return status"""
        try:
            with self.engine.connect() as conn:
                # Test basic connectivity
                result = conn.execute(text("SELECT 1 as test"))
                test_result = result.fetchone()[0]

                # Get database info
                db_info = conn.execute(text("SELECT VERSION() as version")).fetchone()[
                    0
                ]

                # Get table count
                tables = self.get_tables()

                return {
                    "connected": True,
                    "database_version": db_info,
                    "table_count": len(tables),
                    "tables": tables[:10],  # First 10 tables
                    "test_query_result": test_result,
                }
        except Exception as e:
            return {"connected": False, "error": str(e)}

    def close(self):
        """Close database connection"""
        if self.engine:
            self.engine.dispose()
            logger.info("Railway database connection closed")

    def _get_or_create_machine_id(
        self, local_db_session, machine_name: str
    ) -> Optional[int]:
        """Get machine_id from local database or create machine if not exists"""
        from app.crud.machine import get_machine_by_name, create_machine
        from app.schemas.machine import MachineCreate

        try:
            # Try to find existing machine
            existing_machine = get_machine_by_name(local_db_session, machine_name)
            if existing_machine:
                return existing_machine.id

            # Create new machine if not found
            machine_data = MachineCreate(
                name=machine_name, machine_type="CNC", location="Unknown"
            )
            new_machine = create_machine(local_db_session, machine_data)
            local_db_session.commit()
            logger.info(
                f"Created new machine: {machine_name} with ID: {new_machine.id}"
            )
            return new_machine.id

        except Exception as e:
            logger.error(f"Error getting/creating machine {machine_name}: {str(e)}")
            return None
