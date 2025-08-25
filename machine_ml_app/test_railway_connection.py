#!/usr/bin/env python3

"""
Test script to verify Railway MySQL database connection
Run this script to test the database connection before starting the main application
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.core.railway_database import RailwayDBConnection
from app.services.data_sync_service import DataSyncService
from app.core.database import SessionLocal
import json

def test_railway_connection():
    """Test Railway database connection and basic operations"""
    
    print("🚀 Testing Railway MySQL Database Connection...")
    print("=" * 60)
    
    try:
        # Test basic connection
        print("1. Testing database connection...")
        railway_db = RailwayDBConnection()
        connection_status = railway_db.test_connection()
        
        if connection_status['connected']:
            print("✅ Connection successful!")
            print(f"   Database version: {connection_status['database_version']}")
            print(f"   Tables found: {connection_status['table_count']}")
            print(f"   Sample tables: {', '.join(connection_status['tables'][:5])}")
        else:
            print("❌ Connection failed!")
            print(f"   Error: {connection_status['error']}")
            return False
        
        print("\n2. Discovering database schema...")
        # Test schema discovery
        db_session = SessionLocal()
        sync_service = DataSyncService(db_session)
        
        discovery_results = sync_service.discover_railway_schema()
        print(f"   Tables analyzed: {len(discovery_results['tables'])}")
        print(f"   CIMCO data detected: {discovery_results['cimco_data_found']}")
        
        if discovery_results['cimco_data_found']:
            print("   Recommended mappings:")
            for table, mapping in discovery_results['recommended_mappings'].items():
                print(f"     - {table}: {mapping['table_type']} (confidence: {mapping['confidence']:.2f})")
        
        print("\n3. Auto-detecting CIMCO table...")
        cimco_table = sync_service.auto_detect_cimco_table()
        
        if cimco_table:
            print("✅ CIMCO-like table found!")
            print(f"   Table: {cimco_table['table_name']}")
            print(f"   Columns: {len(cimco_table['columns'])}")
            print(f"   Sample columns: {', '.join(cimco_table['columns'][:5])}")
            print(f"   Confidence: {cimco_table['confidence']:.2f}")
            print(f"   Sample data rows: {cimco_table['row_count']}")
        else:
            print("⚠️  No obvious CIMCO table detected")
            print("   You may need to provide custom column mappings")
        
        print("\n4. Testing data query...")
        # Test a simple query on the first table
        tables = railway_db.get_tables()
        if tables:
            first_table = tables[0]
            try:
                sample_data = railway_db.query_data(f"SELECT * FROM {first_table} LIMIT 3")
                print(f"✅ Successfully queried table '{first_table}'")
                print(f"   Columns: {list(sample_data.columns) if not sample_data.empty else 'No data'}")
                print(f"   Rows: {len(sample_data)}")
            except Exception as e:
                print(f"⚠️  Could not query table '{first_table}': {str(e)}")
        
        print("\n" + "=" * 60)
        print("🎉 Railway connection test completed successfully!")
        
        # Provide setup recommendations
        print("\n📋 Setup Recommendations:")
        recommendations = sync_service.get_sync_recommendations()
        
        for i, step in enumerate(recommendations['steps'], 1):
            print(f"   {step}")
        
        print(f"\n🔗 API Endpoints to use:")
        for name, endpoint in recommendations['endpoints'].items():
            print(f"   {name}: {endpoint}")
        
        # Clean up
        sync_service.close()
        railway_db.close()
        db_session.close()
        
        return True
        
    except Exception as e:
        print(f"❌ Test failed with error: {str(e)}")
        print("\n🔧 Troubleshooting:")
        print("   1. Check that Railway database is running")
        print("   2. Verify connection details in config.py")
        print("   3. Ensure PyMySQL is installed: pip install PyMySQL")
        print("   4. Check firewall settings")
        return False

def main():
    """Main test function"""
    
    print("CIMCO Machine Learning - Railway Database Test")
    print("=" * 60)
    
    success = test_railway_connection()
    
    if success:
        print("\n✅ All tests passed! You can now start the main application.")
        print("\nTo start the application:")
        print("   uvicorn app.main:app --reload")
        print("\nThen visit: http://localhost:8000/docs")
        return 0
    else:
        print("\n❌ Tests failed. Please fix the issues before proceeding.")
        return 1

if __name__ == "__main__":
    exit(main())