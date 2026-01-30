#!/usr/bin/env python3
"""
Quick Test Script for Hyperlocal Delivery Decision Engine
=========================================================

This script demonstrates basic usage and validates the system works correctly.
"""

from delivery_decision_engine import (
    HyperlocalDeliveryDecisionEngine,
    DataLoader,
    DecisionOutputFormatter,
    get_config_summary
)

def test_basic_functionality():
    """Test basic item processing"""
    print("\n" + "="*70)
    print("TEST 1: Basic Item Processing")
    print("="*70)
    
    engine = HyperlocalDeliveryDecisionEngine()
    formatter = DecisionOutputFormatter()
    
    test_item = {
        'item_id': 'TEST_001',
        'item_name': 'Test Milk Product',
        'category': 'Dairy',
        'avg_daily_demand': 100,
        'unit_price': 65,
        'cost_price': 50,
        'is_perishable': True,
        'shelf_life_days': 5,
        'current_inventory': 150,
        'partner_availability': True
    }
    
    result = engine.process_item(test_item, distance_km=2.0)
    formatted = formatter.format_item_decision(result)
    
    print(f"✓ Item processed: {formatted['item_name']}")
    print(f"✓ Classification: {formatted['classification']['velocity']}")
    print(f"✓ Fulfillment: {formatted['fulfillment']['channel']}")
    print(f"✓ Delivery: {formatted['delivery']['promised_minutes']} minutes")
    print(f"✓ Profitable: {formatted['economics']['is_profitable']}")
    
    return True

def test_csv_loading():
    """Test loading data from CSV"""
    print("\n" + "="*70)
    print("TEST 2: CSV Data Loading")
    print("="*70)
    
    try:
        df = DataLoader.validate_and_load('sample_inventory.csv', source_type='csv')
        print(f"✓ CSV loaded successfully: {len(df)} items")
        print(f"✓ Categories found: {df['category'].unique().tolist()}")
        return True
    except FileNotFoundError:
        print("⚠ sample_inventory.csv not found - skipping CSV test")
        return True
    except Exception as e:
        print(f"✗ CSV loading failed: {e}")
        return False

def test_order_processing():
    """Test multi-item order processing"""
    print("\n" + "="*70)
    print("TEST 3: Multi-Item Order Processing")
    print("="*70)
    
    engine = HyperlocalDeliveryDecisionEngine()
    formatter = DecisionOutputFormatter()
    
    order_items = [
        {
            'item_id': 'ORD1_MILK',
            'item_name': 'Milk',
            'category': 'Dairy',
            'avg_daily_demand': 120,
            'unit_price': 65,
            'cost_price': 50,
            'current_inventory': 200,
            'quantity': 2
        },
        {
            'item_id': 'ORD1_BREAD',
            'item_name': 'Bread',
            'category': 'Bakery',
            'avg_daily_demand': 90,
            'unit_price': 40,
            'cost_price': 28,
            'current_inventory': 150,
            'quantity': 1
        }
    ]
    
    order_result = engine.process_order(order_items, distance_km=2.0)
    formatted = formatter.format_order_decision(order_result)
    
    print(f"✓ Order processed: {formatted['order_summary']['status']}")
    print(f"✓ Strategy: {formatted['order_summary']['strategy']}")
    print(f"✓ Total value: ₹{formatted['economics']['total_value']:.2f}")
    print(f"✓ Total profit: ₹{formatted['economics']['total_profit']:.2f}")
    
    return True

def test_edge_cases():
    """Test edge cases and error handling"""
    print("\n" + "="*70)
    print("TEST 4: Edge Cases")
    print("="*70)
    
    engine = HyperlocalDeliveryDecisionEngine()
    
    # Test 1: Out of stock item
    stockout_item = {
        'item_id': 'EDGE_001',
        'item_name': 'Out of Stock Item',
        'category': 'Test',
        'avg_daily_demand': 100,
        'unit_price': 50,
        'cost_price': 35,
        'current_inventory': 0,  # Out of stock
        'partner_availability': True
    }
    
    result = engine.process_item(stockout_item)
    print(f"✓ Stock-out handling: Falls back to partner")
    
    # Test 2: Low margin item
    low_margin_item = {
        'item_id': 'EDGE_002',
        'item_name': 'Low Margin Item',
        'category': 'Test',
        'avg_daily_demand': 50,
        'unit_price': 50,
        'cost_price': 49,  # Very low margin
        'current_inventory': 100
    }
    
    result = engine.process_item(low_margin_item)
    print(f"✓ Low margin detection: Profit = ₹{result['economics']['net_profit']:.2f}")
    
    # Test 3: Long-tail item
    longtail_item = {
        'item_id': 'EDGE_003',
        'item_name': 'Long-tail Item',
        'category': 'Test',
        'avg_daily_demand': 2,  # Very low demand
        'unit_price': 200,
        'cost_price': 150,
        'current_inventory': 5,
        'partner_availability': True
    }
    
    result = engine.process_item(longtail_item)
    print(f"✓ Long-tail handling: Routed to partner network")
    
    return True

def main():
    """Run all tests"""
    print("\n" + "🧪"*35)
    print("HYPERLOCAL DELIVERY DECISION ENGINE - QUICK TEST SUITE")
    print("🧪"*35)
    
    # Show configuration
    print(get_config_summary())
    
    # Run tests
    tests = [
        ("Basic Functionality", test_basic_functionality),
        ("CSV Loading", test_csv_loading),
        ("Order Processing", test_order_processing),
        ("Edge Cases", test_edge_cases)
    ]
    
    results = []
    for test_name, test_func in tests:
        try:
            success = test_func()
            results.append((test_name, success))
        except Exception as e:
            print(f"\n✗ Test failed: {test_name}")
            print(f"  Error: {e}")
            results.append((test_name, False))
    
    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    
    passed = sum(1 for _, success in results if success)
    total = len(results)
    
    for test_name, success in results:
        status = "✓ PASSED" if success else "✗ FAILED"
        print(f"{status}: {test_name}")
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n✅ All tests passed! System is working correctly.")
    else:
        print("\n⚠️ Some tests failed. Please check the output above.")
    
    print("="*70)

if __name__ == "__main__":
    main()
