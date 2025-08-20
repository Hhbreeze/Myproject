#!/usr/bin/env python3
"""
Focused test for JW Image Explorer optimization review
Testing the specific requirements from the review request
"""

import requests
import time
import sys
from datetime import datetime

class ReviewFocusedTester:
    def __init__(self, base_url="https://jwpic-explorer.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })

    def test_speed_requirement(self):
        """Priority 1: Test that Jesus search completes in under 20 seconds"""
        print("🚀 PRIORITY 1: SPEED TEST")
        print("=" * 50)
        print("Testing Jesus search speed (must be under 20 seconds)")
        
        payload = {
            "query": "Jesus",
            "site": "www.jw.org",
            "max_results": 30
        }
        
        try:
            start_time = time.time()
            response = self.session.post(f"{self.api_url}/search-images", json=payload, timeout=25)
            end_time = time.time()
            search_time = end_time - start_time
            
            print(f"⏱️  Search completed in: {search_time:.2f} seconds")
            
            if search_time <= 20:
                print(f"✅ SPEED TEST PASSED: {search_time:.2f}s ≤ 20s")
                speed_passed = True
            else:
                print(f"❌ SPEED TEST FAILED: {search_time:.2f}s > 20s")
                speed_passed = False
            
            if response.status_code == 200:
                data = response.json()
                results_count = len(data.get('results', []))
                print(f"📊 Results returned: {results_count} images")
                return speed_passed, data, search_time
            else:
                print(f"❌ API Error: {response.status_code}")
                return False, {}, search_time
                
        except Exception as e:
            print(f"❌ Exception during speed test: {str(e)}")
            return False, {}, 0

    def test_relevance_requirement(self, search_data):
        """Priority 2: Test that Jesus search returns relevant Jesus images, not generic JW content"""
        print("\n🎯 PRIORITY 2: RELEVANCE TEST")
        print("=" * 50)
        print("Analyzing Jesus search results for relevance...")
        
        if not search_data or 'results' not in search_data:
            print("❌ No search data to analyze")
            return False
        
        results = search_data['results']
        if not results:
            print("❌ No results to analyze")
            return False
        
        print(f"📋 Analyzing {len(results)} results...")
        
        # Analyze each result for relevance
        relevant_count = 0
        generic_jw_count = 0
        jesus_specific_count = 0
        
        # Keywords that indicate actual Jesus content
        jesus_keywords = [
            'jesus', 'christ', 'savior', 'messiah', 'son of god', 'nazareth', 
            'galilee', 'disciples', 'apostles', 'teaching', 'miracles', 'children'
        ]
        
        # Keywords that indicate generic JW content (should be penalized)
        generic_jw_keywords = [
            'jehovah witness', 'watchtower', 'brochure', 'meeting', 'convention',
            'smartphone', 'girl engrossed', 'bible study', 'delivering talk',
            'visiting woman', 'reading bible', 'translation', 'headquarters'
        ]
        
        print("\n📝 DETAILED ANALYSIS:")
        for i, img in enumerate(results[:10], 1):  # Analyze first 10 results
            alt_text = img.get('alt', '').lower()
            title_text = img.get('title', '').lower()
            combined_text = f"{alt_text} {title_text}"
            
            print(f"\n{i}. Alt: '{img.get('alt', 'N/A')}'")
            print(f"   Title: '{img.get('title', 'N/A')}'")
            print(f"   URL: {img.get('url', 'N/A')[:60]}...")
            
            # Check for Jesus-specific content
            jesus_matches = [kw for kw in jesus_keywords if kw in combined_text]
            generic_matches = [kw for kw in generic_jw_keywords if kw in combined_text]
            
            if jesus_matches:
                jesus_specific_count += 1
                print(f"   ✅ JESUS-SPECIFIC: {', '.join(jesus_matches)}")
                relevant_count += 1
            elif generic_matches:
                generic_jw_count += 1
                print(f"   ❌ GENERIC JW CONTENT: {', '.join(generic_matches)}")
            else:
                print(f"   ⚠️  NEUTRAL/UNCLEAR")
                # If it has "jesus" or "christ" in alt/title, count as relevant
                if 'jesus' in combined_text or 'christ' in combined_text:
                    relevant_count += 1
                    print(f"   → Contains Jesus/Christ, counting as relevant")
        
        print(f"\n📊 RELEVANCE SUMMARY:")
        print(f"   Jesus-specific images: {jesus_specific_count}")
        print(f"   Generic JW content: {generic_jw_count}")
        print(f"   Total relevant: {relevant_count}")
        print(f"   Total analyzed: {min(10, len(results))}")
        
        # Calculate relevance score
        analyzed_count = min(10, len(results))
        relevance_percentage = (relevant_count / analyzed_count) * 100 if analyzed_count > 0 else 0
        
        print(f"   Relevance score: {relevance_percentage:.1f}%")
        
        # Test passes if:
        # 1. At least 60% of results are relevant
        # 2. Generic JW content is less than 30%
        # 3. At least some Jesus-specific content exists
        
        relevance_passed = (
            relevance_percentage >= 60 and 
            (generic_jw_count / analyzed_count) < 0.3 and
            jesus_specific_count > 0
        )
        
        if relevance_passed:
            print("✅ RELEVANCE TEST PASSED")
            print("   - Good ratio of Jesus-specific content")
            print("   - Low generic JW content")
        else:
            print("❌ RELEVANCE TEST FAILED")
            if relevance_percentage < 60:
                print(f"   - Low relevance: {relevance_percentage:.1f}% < 60%")
            if (generic_jw_count / analyzed_count) >= 0.3:
                print(f"   - Too much generic content: {(generic_jw_count / analyzed_count)*100:.1f}% ≥ 30%")
            if jesus_specific_count == 0:
                print("   - No Jesus-specific content found")
        
        return relevance_passed

    def test_frontend_integration(self):
        """Priority 3: Test frontend integration"""
        print("\n🌐 PRIORITY 3: FRONTEND INTEGRATION TEST")
        print("=" * 50)
        print("Testing frontend accessibility...")
        
        try:
            # Test frontend is accessible
            response = self.session.get(self.base_url, timeout=10)
            
            if response.status_code == 200:
                print("✅ Frontend is accessible")
                print(f"   Status: {response.status_code}")
                print(f"   Content length: {len(response.text)} characters")
                
                # Check if it contains expected React app elements
                content = response.text.lower()
                react_indicators = [
                    'jw image explorer',
                    'search images',
                    'react',
                    'search term'
                ]
                
                found_indicators = [ind for ind in react_indicators if ind in content]
                print(f"   Found indicators: {', '.join(found_indicators)}")
                
                if len(found_indicators) >= 2:
                    print("✅ Frontend appears to be properly loaded")
                    return True
                else:
                    print("⚠️  Frontend may not be fully loaded")
                    return False
            else:
                print(f"❌ Frontend not accessible: {response.status_code}")
                return False
                
        except Exception as e:
            print(f"❌ Frontend integration test failed: {str(e)}")
            return False

    def run_review_tests(self):
        """Run all review-focused tests"""
        print("🔍 JW IMAGE EXPLORER OPTIMIZATION REVIEW")
        print("Testing the specific optimizations mentioned in the review request")
        print("=" * 70)
        print(f"Test started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Testing URL: {self.base_url}")
        print()
        
        # Priority 1: Speed Test
        speed_passed, search_data, search_time = self.test_speed_requirement()
        
        # Priority 2: Relevance Test (only if we have data)
        relevance_passed = False
        if search_data:
            relevance_passed = self.test_relevance_requirement(search_data)
        
        # Priority 3: Frontend Integration Test
        frontend_passed = self.test_frontend_integration()
        
        # Final Summary
        print("\n" + "=" * 70)
        print("🏁 FINAL REVIEW RESULTS")
        print("=" * 70)
        
        tests_passed = sum([speed_passed, relevance_passed, frontend_passed])
        total_tests = 3
        
        print(f"📊 Overall Score: {tests_passed}/{total_tests} tests passed")
        print()
        print("📋 DETAILED RESULTS:")
        print(f"   🚀 Speed Test (< 20s):        {'✅ PASSED' if speed_passed else '❌ FAILED'}")
        if speed_passed:
            print(f"      → Search completed in {search_time:.2f} seconds")
        
        print(f"   🎯 Relevance Test:             {'✅ PASSED' if relevance_passed else '❌ FAILED'}")
        if relevance_passed:
            print(f"      → Jesus search returns relevant content")
        
        print(f"   🌐 Frontend Integration:       {'✅ PASSED' if frontend_passed else '❌ FAILED'}")
        if frontend_passed:
            print(f"      → Frontend is accessible and working")
        
        print()
        
        if tests_passed == total_tests:
            print("🎉 ALL OPTIMIZATION GOALS ACHIEVED!")
            print("   The JW Image Explorer optimizations are working as expected.")
        elif tests_passed >= 2:
            print("✅ MOSTLY SUCCESSFUL")
            print("   Most optimization goals achieved, minor issues remain.")
        else:
            print("❌ OPTIMIZATION GOALS NOT MET")
            print("   Significant issues found that need attention.")
        
        print()
        print("🔄 NEXT STEPS:")
        if not speed_passed:
            print("   - Investigate search speed optimization")
        if not relevance_passed:
            print("   - Review relevance scoring algorithm")
        if not frontend_passed:
            print("   - Check frontend deployment and integration")
        
        return tests_passed == total_tests

def main():
    tester = ReviewFocusedTester()
    success = tester.run_review_tests()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())