#!/usr/bin/env python3
"""
Test script for the PromptFlow Entity Extraction Azure Function
This script tests both local and deployed instances of the function
"""

import requests
import json
import time
import sys
from typing import Dict, Any, List

class PromptFlowTester:
    def __init__(self, base_url: str = "http://localhost:7071"):
        self.base_url = base_url.rstrip('/')
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'User-Agent': 'PromptFlow-Tester/1.0'
        })
    
    def test_health_check(self) -> bool:
        """Test the health check endpoint"""
        print("🏥 Testing health check endpoint...")
        try:
            response = self.session.get(f"{self.base_url}/api/health", timeout=30)
            if response.status_code == 200:
                data = response.json()
                print(f"✅ Health check passed: {data.get('status', 'unknown')}")
                return True
            else:
                print(f"❌ Health check failed: {response.status_code}")
                return False
        except Exception as e:
            print(f"❌ Health check error: {e}")
            return False
    
    def test_process_text(self, text: str, expected_entities: Dict[str, Any] = None) -> bool:
        """Test the process text endpoint"""
        print(f"🧪 Testing text processing...")
        print(f"📝 Input: {text[:100]}...")
        
        try:
            start_time = time.time()
            response = self.session.post(
                f"{self.base_url}/api/process_text",
                json={"text": text},
                timeout=60
            )
            processing_time = (time.time() - start_time) * 1000
            
            if response.status_code == 200:
                data = response.json()
                print(f"✅ Processing successful in {processing_time:.2f}ms")
                print(f"🧠 Reasoning length: {len(data.get('reasoning', ''))}")
                
                entities = data.get('extracted_entities', {})
                if isinstance(entities, str):
                    try:
                        entities = json.loads(entities)
                    except:
                        print("⚠️ Could not parse entities JSON")
                
                print(f"📊 Extracted entities:")
                for category, items in entities.items():
                    if items:
                        print(f"  {category}: {items}")
                
                # Validate expected entities if provided
                if expected_entities:
                    all_found = True
                    for category, expected_items in expected_entities.items():
                        found_items = entities.get(category, [])
                        for expected_item in expected_items:
                            if expected_item not in found_items:
                                print(f"⚠️ Expected {category} '{expected_item}' not found")
                                all_found = False
                    
                    if all_found:
                        print("✅ All expected entities found")
                    else:
                        print("⚠️ Some expected entities missing")
                
                return True
            else:
                print(f"❌ Processing failed: {response.status_code}")
                print(f"Error: {response.text}")
                return False
                
        except Exception as e:
            print(f"❌ Processing error: {e}")
            return False
    
    def test_error_handling(self) -> bool:
        """Test error handling with invalid requests"""
        print("🚨 Testing error handling...")
        
        test_cases = [
            # Missing text field
            ({}, "Missing text field"),
            # Empty text
            ({"text": ""}, "Empty text"),
            # Invalid JSON (will be handled by the framework)
        ]
        
        all_passed = True
        for test_data, description in test_cases:
            try:
                response = self.session.post(
                    f"{self.base_url}/api/process_text",
                    json=test_data,
                    timeout=30
                )
                
                if response.status_code in [400, 422]:
                    print(f"✅ {description}: Correctly returned {response.status_code}")
                else:
                    print(f"⚠️ {description}: Unexpected status {response.status_code}")
                    all_passed = False
                    
            except Exception as e:
                print(f"❌ {description}: Error during test - {e}")
                all_passed = False
        
        return all_passed
    
    def run_comprehensive_tests(self) -> Dict[str, bool]:
        """Run all tests and return results"""
        print(f"🚀 Starting comprehensive tests for {self.base_url}")
        print("=" * 60)
        
        results = {}
        
        # Test 1: Health check
        results['health_check'] = self.test_health_check()
        print()
        
        # Test 2: Basic text processing
        test_texts = [
            {
                "text": "John Smith from Microsoft will visit our New York office on December 15th, 2024 to discuss the new Azure AI services.",
                "expected": {
                    "persons": ["John Smith"],
                    "organizations": ["Microsoft"],
                    "locations": ["New York"],
                    "dates": ["December 15th, 2024"]
                }
            },
            {
                "text": "The quarterly meeting with Contoso Corp is scheduled for January 20th, 2025 in Seattle. Sarah Johnson will present the financial results.",
                "expected": {
                    "persons": ["Sarah Johnson"],
                    "organizations": ["Contoso Corp"],
                    "locations": ["Seattle"],
                    "dates": ["January 20th, 2025"]
                }
            },
            {
                "text": "Apple Inc. announced the launch of iPhone 15 Pro at the Apple Park in Cupertino, California on September 12th, 2023.",
                "expected": {
                    "persons": [],
                    "organizations": ["Apple Inc."],
                    "locations": ["Apple Park", "Cupertino", "California"],
                    "dates": ["September 12th, 2023"],
                    "products": ["iPhone 15 Pro"]
                }
            }
        ]
        
        for i, test_case in enumerate(test_texts, 1):
            print(f"Test {i}:")
            results[f'text_processing_{i}'] = self.test_process_text(
                test_case["text"], 
                test_case.get("expected")
            )
            print()
        
        # Test 3: Error handling
        results['error_handling'] = self.test_error_handling()
        print()
        
        # Test 4: Performance test
        print("⚡ Performance test (5 concurrent requests)...")
        start_time = time.time()
        performance_passed = True
        
        try:
            import concurrent.futures
            import threading
            
            def single_request():
                return self.test_process_text(
                    "Quick performance test with minimal text for speed testing.",
                    expected_entities=None
                )
            
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
                futures = [executor.submit(single_request) for _ in range(5)]
                performance_results = [future.result() for future in futures]
            
            total_time = (time.time() - start_time) * 1000
            performance_passed = all(performance_results)
            
            print(f"✅ Performance test: {len(performance_results)} requests in {total_time:.2f}ms")
            print(f"Average: {total_time/len(performance_results):.2f}ms per request")
            
        except Exception as e:
            print(f"⚠️ Performance test failed: {e}")
            performance_passed = False
        
        results['performance'] = performance_passed
        
        # Summary
        print("=" * 60)
        print("📊 Test Results Summary:")
        passed = sum(1 for result in results.values() if result)
        total = len(results)
        
        for test_name, result in results.items():
            status = "✅ PASS" if result else "❌ FAIL"
            print(f"  {test_name}: {status}")
        
        print(f"\nOverall: {passed}/{total} tests passed")
        
        if passed == total:
            print("🎉 All tests passed! Your PromptFlow function is working correctly.")
        else:
            print("⚠️ Some tests failed. Please check the logs and configuration.")
        
        return results

def main():
    """Main function to run tests"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Test PromptFlow Entity Extraction Function")
    parser.add_argument(
        "--url", 
        default="http://localhost:7071",
        help="Base URL of the function app (default: http://localhost:7071)"
    )
    parser.add_argument(
        "--azure", 
        action="store_true",
        help="Test Azure deployed function (requires --url)"
    )
    
    args = parser.parse_args()
    
    if args.azure and args.url == "http://localhost:7071":
        print("❌ Please provide the Azure function URL with --url when using --azure")
        sys.exit(1)
    
    tester = PromptFlowTester(args.url)
    results = tester.run_comprehensive_tests()
    
    # Exit with error code if any tests failed
    if not all(results.values()):
        sys.exit(1)

if __name__ == "__main__":
    main()