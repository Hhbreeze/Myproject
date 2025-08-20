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
        print("🚀 Starting JW Image Explorer API Tests")
        print("=" * 50)
        
        # Test API availability
        if not self.test_api_root():
            print("❌ API is not accessible. Stopping tests.")
            return False
        
        # Core functionality tests
        search_success, search_data = self.test_search_images_noah()
        
        # Only test download if search was successful
        if search_success:
            self.test_download_image()
        
        # Additional tests
        self.test_search_images_different_site()
        self.test_search_images_invalid_query()
        self.test_download_invalid_url()
        self.test_status_endpoints()
        
        # Print summary
        print("=" * 50)
        print(f"📊 Test Summary: {self.tests_passed}/{self.tests_run} tests passed")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed!")
            return True
        else:
            print(f"⚠️  {self.tests_run - self.tests_passed} tests failed")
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