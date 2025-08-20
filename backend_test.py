import requests
import sys
import json
from datetime import datetime
import time

class JWImageExplorerAPITester:
    def __init__(self, base_url="https://jwpic-explorer.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.tests_run = 0
        self.tests_passed = 0
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })

    def log_test(self, name, success, details=""):
        """Log test results"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name} - PASSED")
        else:
            print(f"❌ {name} - FAILED")
        
        if details:
            print(f"   Details: {details}")
        print()

    def test_api_root(self):
        """Test API root endpoint"""
        try:
            response = self.session.get(f"{self.api_url}/")
            success = response.status_code == 200
            
            if success:
                data = response.json()
                details = f"Response: {data}"
            else:
                details = f"Status: {response.status_code}, Response: {response.text}"
            
            self.log_test("API Root Endpoint", success, details)
            return success
            
        except Exception as e:
            self.log_test("API Root Endpoint", False, f"Exception: {str(e)}")
            return False

    def test_search_images_noah(self):
        """Test searching for Noah images on jw.org"""
        try:
            payload = {
                "query": "Noah",
                "site": "www.jw.org",
                "max_results": 10
            }
            
            print("🔍 Searching for Noah images on www.jw.org...")
            response = self.session.post(f"{self.api_url}/search-images", json=payload)
            
            success = response.status_code == 200
            
            if success:
                data = response.json()
                results_count = len(data.get('results', []))
                details = f"Found {results_count} images. Query: {data.get('query')}, Site: {data.get('site')}"
                
                # Store first image URL for download test
                if results_count > 0:
                    self.test_image_url = data['results'][0]['url']
                    details += f" | First image URL: {self.test_image_url[:50]}..."
                
            else:
                details = f"Status: {response.status_code}, Response: {response.text[:200]}"
            
            self.log_test("Search Images - Noah on JW.org", success, details)
            return success, data if success else {}
            
        except Exception as e:
            self.log_test("Search Images - Noah on JW.org", False, f"Exception: {str(e)}")
            return False, {}

    def test_enhanced_search_jesus(self):
        """Test enhanced search for Jesus - should return many more images (50-100)"""
        try:
            payload = {
                "query": "Jesus",
                "site": "www.jw.org",
                "max_results": 100  # Test the enhanced limit
            }
            
            print("🔍 Testing enhanced search for 'Jesus' images (expecting 50+ results)...")
            start_time = time.time()
            response = self.session.post(f"{self.api_url}/search-images", json=payload, timeout=60)
            search_time = time.time() - start_time
            
            success = response.status_code == 200
            
            if success:
                data = response.json()
                results_count = len(data.get('results', []))
                total_found = data.get('total_found', results_count)
                
                # Check if we got the expected high number of results
                enhanced_success = results_count >= 20  # At least 20 images for popular term
                
                details = f"Found {results_count} images (total_found: {total_found}) in {search_time:.2f}s"
                
                if enhanced_success:
                    details += " ✅ Enhanced search working - good result count"
                else:
                    details += " ⚠️ Lower than expected results for popular term"
                
                # Analyze image sources to verify comprehensive coverage
                if results_count > 0:
                    sample_urls = [img.get('url', '') for img in data['results'][:5]]
                    details += f" | Sample URLs: {', '.join([url[:30] + '...' for url in sample_urls])}"
                
                success = success and enhanced_success
                
            else:
                details = f"Status: {response.status_code}, Response: {response.text[:200]}"
            
            self.log_test("Enhanced Search - Jesus (High Volume)", success, details)
            return success, data if success else {}
            
        except Exception as e:
            self.log_test("Enhanced Search - Jesus (High Volume)", False, f"Exception: {str(e)}")
            return False, {}

    def test_comprehensive_coverage(self):
        """Test that search covers multiple JW.org sections"""
        try:
            payload = {
                "query": "Bible",
                "site": "www.jw.org", 
                "max_results": 50
            }
            
            print("🔍 Testing comprehensive coverage across JW.org sections...")
            response = self.session.post(f"{self.api_url}/search-images", json=payload, timeout=45)
            
            success = response.status_code == 200
            
            if success:
                data = response.json()
                results = data.get('results', [])
                results_count = len(results)
                
                # Analyze page URLs to verify coverage of different sections
                page_urls = [img.get('page_url', '') for img in results]
                unique_sections = set()
                
                for url in page_urls:
                    if '/library/magazines/' in url:
                        unique_sections.add('magazines')
                    elif '/library/books/' in url:
                        unique_sections.add('books')
                    elif '/bible/' in url:
                        unique_sections.add('bible')
                    elif '/library/videos/' in url:
                        unique_sections.add('videos')
                    elif '/bible-stories/' in url:
                        unique_sections.add('bible-stories')
                
                coverage_score = len(unique_sections)
                details = f"Found {results_count} images from {coverage_score} different sections: {', '.join(unique_sections)}"
                
                # Good coverage means at least 2-3 different sections
                comprehensive_success = coverage_score >= 2 and results_count >= 10
                
                if comprehensive_success:
                    details += " ✅ Good section coverage"
                else:
                    details += " ⚠️ Limited section coverage"
                
                success = success and comprehensive_success
                
            else:
                details = f"Status: {response.status_code}, Response: {response.text[:200]}"
            
            self.log_test("Comprehensive Coverage Test", success, details)
            return success
            
        except Exception as e:
            self.log_test("Comprehensive Coverage Test", False, f"Exception: {str(e)}")
            return False

    def test_maximum_image_count(self):
        """Test maximum image count capability with popular search term"""
        try:
            payload = {
                "query": "God",
                "site": "www.jw.org",
                "max_results": 100  # Test maximum limit
            }
            
            print("🔍 Testing maximum image count with 'God' search...")
            start_time = time.time()
            response = self.session.post(f"{self.api_url}/search-images", json=payload, timeout=90)
            search_time = time.time() - start_time
            
            success = response.status_code == 200
            
            if success:
                data = response.json()
                results_count = len(data.get('results', []))
                
                # For a very popular term like "God", we should get substantial results
                high_volume_success = results_count >= 30
                
                details = f"Found {results_count} images in {search_time:.2f}s"
                
                if high_volume_success:
                    details += " ✅ High volume search successful"
                    
                    # Check for image quality indicators
                    quality_indicators = 0
                    for img in data['results'][:10]:  # Check first 10
                        if img.get('alt') and len(img['alt']) > 10:
                            quality_indicators += 1
                        if img.get('size_info'):
                            quality_indicators += 1
                    
                    details += f" | Quality indicators in first 10: {quality_indicators}/20"
                else:
                    details += " ⚠️ Lower volume than expected for popular term"
                
                success = success and high_volume_success
                
            else:
                details = f"Status: {response.status_code}, Response: {response.text[:200]}"
            
            self.log_test("Maximum Image Count Test", success, details)
            return success
            
        except Exception as e:
            self.log_test("Maximum Image Count Test", False, f"Exception: {str(e)}")
            return False

    def test_search_images_different_site(self):
        """Test searching on a different site"""
        try:
            payload = {
                "query": "nature",
                "site": "example.com",
                "max_results": 5
            }
            
            print("🔍 Searching for nature images on example.com...")
            response = self.session.post(f"{self.api_url}/search-images", json=payload)
            
            success = response.status_code == 200
            
            if success:
                data = response.json()
                results_count = len(data.get('results', []))
                details = f"Found {results_count} images on {data.get('site')}"
            else:
                details = f"Status: {response.status_code}, Response: {response.text[:200]}"
            
            self.log_test("Search Images - Different Site", success, details)
            return success
            
        except Exception as e:
            self.log_test("Search Images - Different Site", False, f"Exception: {str(e)}")
            return False

    def test_search_images_invalid_query(self):
        """Test search with empty/invalid query"""
        try:
            payload = {
                "query": "",
                "site": "www.jw.org",
                "max_results": 10
            }
            
            response = self.session.post(f"{self.api_url}/search-images", json=payload)
            
            # Should either return empty results or handle gracefully
            success = response.status_code in [200, 400]
            
            if response.status_code == 200:
                data = response.json()
                details = f"Empty query handled gracefully. Results: {len(data.get('results', []))}"
            else:
                details = f"Status: {response.status_code} (expected 400 for empty query)"
            
            self.log_test("Search Images - Empty Query", success, details)
            return success
            
        except Exception as e:
            self.log_test("Search Images - Empty Query", False, f"Exception: {str(e)}")
            return False

    def test_download_image(self):
        """Test downloading an image"""
        if not hasattr(self, 'test_image_url'):
            self.log_test("Download Image", False, "No test image URL available from search")
            return False
            
        try:
            # Test download endpoint
            params = {'url': self.test_image_url}
            
            print(f"📥 Downloading image: {self.test_image_url[:50]}...")
            response = self.session.get(f"{self.api_url}/download-image", params=params)
            
            success = response.status_code == 200
            
            if success:
                content_type = response.headers.get('content-type', '')
                content_length = len(response.content)
                content_disposition = response.headers.get('content-disposition', '')
                
                details = f"Content-Type: {content_type}, Size: {content_length} bytes"
                if content_disposition:
                    details += f", Disposition: {content_disposition}"
                
                # Verify it's actually image content
                if content_length > 0 and ('image' in content_type or content_length > 1000):
                    details += " | Valid image content received"
                else:
                    success = False
                    details += " | Invalid image content"
                    
            else:
                details = f"Status: {response.status_code}, Response: {response.text[:200]}"
            
            self.log_test("Download Image", success, details)
            return success
            
        except Exception as e:
            self.log_test("Download Image", False, f"Exception: {str(e)}")
            return False

    def test_download_invalid_url(self):
        """Test downloading with invalid URL"""
        try:
            params = {'url': 'https://invalid-url-that-does-not-exist.com/image.jpg'}
            
            response = self.session.get(f"{self.api_url}/download-image", params=params)
            
            # Should return error status
            success = response.status_code in [400, 404, 500]
            
            details = f"Status: {response.status_code} (expected error status for invalid URL)"
            
            self.log_test("Download Image - Invalid URL", success, details)
            return success
            
        except Exception as e:
            self.log_test("Download Image - Invalid URL", False, f"Exception: {str(e)}")
            return False

    def test_status_endpoints(self):
        """Test status check endpoints"""
        try:
            # Test creating a status check
            payload = {"client_name": "test_client"}
            response = self.session.post(f"{self.api_url}/status", json=payload)
            
            create_success = response.status_code == 200
            
            if create_success:
                # Test getting status checks
                get_response = self.session.get(f"{self.api_url}/status")
                get_success = get_response.status_code == 200
                
                if get_success:
                    status_list = get_response.json()
                    details = f"Created and retrieved status. Count: {len(status_list)}"
                else:
                    details = f"Create OK, Get failed: {get_response.status_code}"
                    
                success = create_success and get_success
            else:
                success = False
                details = f"Create failed: {response.status_code}, {response.text[:100]}"
            
            self.log_test("Status Endpoints", success, details)
            return success
            
        except Exception as e:
            self.log_test("Status Endpoints", False, f"Exception: {str(e)}")
            return False

    def run_all_tests(self):
        """Run all backend API tests"""
        print("🚀 Starting JW Image Explorer Enhanced API Tests")
        print("=" * 60)
        
        # Test API availability
        if not self.test_api_root():
            print("❌ API is not accessible. Stopping tests.")
            return False
        
        # Enhanced functionality tests (main focus)
        print("\n🎯 ENHANCED FUNCTIONALITY TESTS")
        print("-" * 40)
        
        enhanced_jesus_success, jesus_data = self.test_enhanced_search_jesus()
        max_count_success = self.test_maximum_image_count()
        coverage_success = self.test_comprehensive_coverage()
        
        # Core functionality tests
        print("\n🔧 CORE FUNCTIONALITY TESTS")
        print("-" * 40)
        
        search_success, search_data = self.test_search_images_noah()
        
        # Only test download if search was successful
        if search_success or enhanced_jesus_success:
            self.test_download_image()
        
        # Additional tests
        print("\n🧪 ADDITIONAL TESTS")
        print("-" * 40)
        
        self.test_search_images_different_site()
        self.test_search_images_invalid_query()
        self.test_download_invalid_url()
        self.test_status_endpoints()
        
        # Print summary
        print("=" * 60)
        print(f"📊 Test Summary: {self.tests_passed}/{self.tests_run} tests passed")
        
        # Highlight enhanced functionality results
        enhanced_tests_passed = sum([enhanced_jesus_success, max_count_success, coverage_success])
        print(f"🎯 Enhanced Functionality: {enhanced_tests_passed}/3 tests passed")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed!")
            return True
        else:
            failed_count = self.tests_run - self.tests_passed
            print(f"⚠️  {failed_count} tests failed")
            
            # Check if enhanced functionality is working
            if enhanced_tests_passed >= 2:
                print("✅ Enhanced functionality appears to be working well")
            else:
                print("❌ Enhanced functionality needs attention")
            
            return False

def main():
    """Main test execution"""
    print(f"Testing JW Image Explorer API at: https://jwpic-explorer.preview.emergentagent.com")
    print(f"Test started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    tester = JWImageExplorerAPITester()
    success = tester.run_all_tests()
    
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())