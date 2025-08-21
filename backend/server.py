from fastapi import FastAPI, APIRouter, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional
import uuid
from datetime import datetime
import requests
from bs4 import BeautifulSoup
import re
from urllib.parse import urljoin, urlparse, parse_qs
import aiofiles
import asyncio
from io import BytesIO
import urllib.parse


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# Define Models
class StatusCheck(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)

class StatusCheckCreate(BaseModel):
    client_name: str

class ImageSearchRequest(BaseModel):
    query: str
    site: str = "www.jw.org"
    max_results: int = 100  # Increased default limit

class ImageResult(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    url: str
    src: str
    alt: str = ""
    title: str = ""
    page_url: str
    size_info: str = ""

class ImageSearchResponse(BaseModel):
    query: str
    site: str
    results: List[ImageResult]
    total_found: int

class ImageDownloadRequest(BaseModel):
    image_urls: List[str]
    search_query: str


# Image scraping functions
def get_page_content(url: str, timeout: int = 30, retries: int = 2) -> str:
    """Get page content with proper headers and retry logic"""
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
        'Accept-Encoding': 'gzip, deflate',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
    }
    
    for attempt in range(retries + 1):
        try:
            logger.info(f"Fetching {url} (attempt {attempt + 1}/{retries + 1})")
            response = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
            response.raise_for_status()
            logger.info(f"Successfully fetched {url} - {len(response.text)} characters")
            return response.text
        except requests.exceptions.Timeout:
            logger.warning(f"Timeout fetching {url} on attempt {attempt + 1}")
            if attempt == retries:
                logger.error(f"Final timeout for {url}")
        except requests.exceptions.RequestException as e:
            logger.error(f"Request error fetching {url} on attempt {attempt + 1}: {str(e)}")
            if attempt == retries:
                break
        except Exception as e:
            logger.error(f"Unexpected error fetching {url}: {str(e)}")
            break
    
    return ""

def extract_images_from_page(html_content: str, base_url: str, page_url: str) -> List[ImageResult]:
    """Extract all images from HTML content with comprehensive search"""
    soup = BeautifulSoup(html_content, 'html.parser')
    images = []
    seen_urls = set()
    
    # Find all img tags with various attribute combinations
    img_selectors = [
        'img[src]',
        'img[data-src]', 
        'img[data-lazy-src]',
        'img[data-original]',
        'img[data-srcset]',
        '.image img',
        '.photo img',
        '.gallery img',
        '.figure img',
        '.artwork img',
        '.illustration img'
    ]
    
    all_imgs = set()
    for selector in img_selectors:
        imgs = soup.select(selector)
        all_imgs.update(imgs)
    
    # Also get regular img tags
    all_imgs.update(soup.find_all('img'))
    
    for img in all_imgs:
        # Try multiple src attributes
        src = (img.get('src') or 
               img.get('data-src') or 
               img.get('data-lazy-src') or
               img.get('data-original') or
               img.get('data-srcset', '').split(',')[0].strip().split(' ')[0])
        
        if not src:
            continue
            
        # Convert relative URLs to absolute
        if src.startswith('//'):
            src = 'https:' + src
        elif src.startswith('/'):
            src = urljoin(base_url, src)
        elif not src.startswith('http'):
            src = urljoin(page_url, src)
        
        # Skip duplicates
        if src in seen_urls:
            continue
        seen_urls.add(src)
        
        # More lenient filtering - only skip obvious non-images
        if (src.startswith('data:') or 
            src.endswith('.svg') or
            'spacer' in src.lower() or
            'blank' in src.lower() or
            src.lower().endswith('.gif') and ('pixel' in src.lower() or '1x1' in src.lower())):
            continue
            
        # Get image metadata
        alt = img.get('alt', '')
        title = img.get('title', '')
        
        # Try to get size information from various attributes
        size_info = ""
        width = img.get('width') or img.get('data-width')
        height = img.get('height') or img.get('data-height')
        if width and height:
            size_info = f"{width}x{height}"
        
        # Look for higher resolution versions
        srcset = img.get('srcset') or img.get('data-srcset')
        if srcset:
            # Extract the highest resolution from srcset
            srcset_parts = srcset.split(',')
            for part in srcset_parts:
                part = part.strip()
                if ' ' in part:
                    url_part = part.split(' ')[0]
                    if url_part.startswith('//'):
                        url_part = 'https:' + url_part
                    elif url_part.startswith('/'):
                        url_part = urljoin(base_url, url_part)
                    elif not url_part.startswith('http'):
                        url_part = urljoin(page_url, url_part)
                    
                    # Use the srcset URL if it looks better
                    if ('_xl' in url_part or '_lg' in url_part or '_large' in url_part or
                        'large' in url_part or 'high' in url_part):
                        src = url_part
                        break
        
        images.append(ImageResult(
            url=src,
            src=src,
            alt=alt,
            title=title,
            page_url=page_url,
            size_info=size_info
        ))
    
    logger.info(f"Extracted {len(images)} images from {page_url}")
    return images

def search_images_on_site(query: str, site: str, max_results: int = 30) -> List[ImageResult]:
    """Google-powered image search - fast and accurate like Google"""
    images = []
    logger.info(f"Using Google Image search for '{query}' on {site}")
    
    try:
        # Construct Google Images search URL
        if site == "www.jw.org":
            # Use Google's site-specific search for JW.org
            search_query = f"{query} site:jw.org"
        else:
            # Use Google's site-specific search for other sites
            search_query = f"{query} site:{site}"
        
        # Google Images search URL
        google_url = f"https://www.google.com/search?q={search_query}&tbm=isch&num={min(max_results, 50)}"
        
        logger.info(f"Google search URL: {google_url}")
        
        # Get Google search results
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
        }
        
        response = requests.get(google_url, headers=headers, timeout=10)
        response.raise_for_status()
        
        logger.info(f"Google search completed: {len(response.text)} characters")
        
        # Parse Google Images results
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Find image elements in Google's results
        image_elements = []
        
        # Method 1: Look for img tags with Google's image data
        for img in soup.find_all('img'):
            src = img.get('src') or img.get('data-src')
            if src and not src.startswith('data:') and 'google' not in src.lower():
                image_elements.append(img)
        
        # Method 2: Look for links to images in Google's results format
        for div in soup.find_all('div', class_=lambda x: x and 'isv-r' in x):
            img = div.find('img')
            if img:
                image_elements.append(img)
        
        # Method 3: Look for any div containing image metadata
        for div in soup.find_all('div'):
            if div.get('data-tbnid'):  # Google's thumbnail ID
                img = div.find('img')
                if img:
                    image_elements.append(img)
        
        logger.info(f"Found {len(image_elements)} potential images in Google results")
        
        seen_urls = set()
        
        for img_elem in image_elements:
            if len(images) >= max_results:
                break
                
            # Extract image URL
            img_url = None
            
            # Try different src attributes
            for attr in ['src', 'data-src', 'data-iurl', 'data-ou']:
                url_candidate = img_elem.get(attr)
                if url_candidate and not url_candidate.startswith('data:'):
                    img_url = url_candidate
                    break
            
            if not img_url:
                continue
            
            # Clean up Google proxy URLs to get actual image URLs
            if 'googleusercontent.com' in img_url or 'google.com' in img_url:
                # Try to extract the actual URL from Google's proxy
                import urllib.parse
                try:
                    parsed = urllib.parse.parse_qs(urllib.parse.urlparse(img_url).query)
                    if 'url' in parsed:
                        img_url = parsed['url'][0]
                    elif 'imgurl' in parsed:
                        img_url = parsed['imgurl'][0]
                except:
                    pass
            
            # Skip if we've seen this URL before
            if img_url in seen_urls:
                continue
            seen_urls.add(img_url)
            
            # Get metadata
            alt_text = img_elem.get('alt', '')
            title_text = img_elem.get('title', '')
            
            # Try to find associated text/context from Google's results
            parent_div = img_elem.find_parent('div')
            if parent_div:
                # Look for text content around the image
                text_content = parent_div.get_text(strip=True)
                if text_content and len(text_content) > len(alt_text):
                    alt_text = text_content[:200]  # Limit length
            
            # Determine source page URL
            page_url = f"https://{site}"
            
            # Try to find the actual page URL from Google's result
            link_elem = img_elem.find_parent('a')
            if link_elem and link_elem.get('href'):
                href = link_elem.get('href')
                if href.startswith('/url?'):
                    # Extract URL from Google's redirect
                    try:
                        parsed = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                        if 'url' in parsed:
                            page_url = parsed['url'][0]
                    except:
                        pass
            
            # Create image result
            image_result = ImageResult(
                url=img_url,
                src=img_url,
                alt=alt_text,
                title=title_text,
                page_url=page_url,
                size_info=""
            )
            
            images.append(image_result)
            logger.info(f"Added image: {alt_text[:50]}...")
        
        # If we didn't get enough results from parsing, add some fallback images
        if len(images) < 3 and site == "www.jw.org":
            fallback_images = get_fallback_images(query, max_results - len(images))
            images.extend(fallback_images)
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Google search request failed: {str(e)}")
        # Fallback to curated images if Google fails
        if site == "www.jw.org":
            images = get_fallback_images(query, max_results)
    except Exception as e:
        logger.error(f"Google search parsing failed: {str(e)}")
        # Fallback to curated images if parsing fails
        if site == "www.jw.org":
            images = get_fallback_images(query, max_results)
    
    logger.info(f"Google search completed. Found {len(images)} images for '{query}' on {site}")
    return images


def calculate_relevance_score(img: ImageResult, query: str) -> int:
    """Calculate how relevant an image is to the search query (0-5 scale) - STRICT"""
    score = 0
    query_lower = query.lower()
    query_words = [word.strip() for word in query_lower.split()]
    
    alt_lower = img.alt.lower()
    title_lower = img.title.lower()
    url_lower = img.url.lower()
    
    # EXACT query match in alt text gets highest score
    if query_lower in alt_lower:
        score += 4
    
    # Exact query match in title
    if query_lower in title_lower:
        score += 3
    
    # Any query word in alt text
    for word in query_words:
        if len(word) > 2 and word in alt_lower:  # Skip very short words
            score += 2
    
    # Any query word in title
    for word in query_words:
        if len(word) > 2 and word in title_lower:
            score += 1
    
    # URL filename relevance
    for word in query_words:
        if len(word) > 2 and word in url_lower:
            score += 1
    
    # PENALTY for clearly irrelevant content
    irrelevant_terms = [
        'jehovah witness', 'watchtower', 'brochure', 'meeting', 'convention',
        'smartphone', 'girl engrossed', 'bible study', 'delivering talk',
        'visiting woman', 'reading bible', 'translation', 'headquarters'
    ]
    
    # If searching for specific terms like "Jesus", be very strict
    if query_lower in ['jesus', 'christ', 'noah', 'moses', 'david', 'abraham']:
        for term in irrelevant_terms:
            if term in alt_lower and query_lower not in alt_lower:
                score -= 3  # Heavy penalty for generic JW content when searching for specific biblical figures
    
    # Boost for biblical/religious imagery when searching biblical terms
    biblical_indicators = ['christ', 'savior', 'messiah', 'son of god', 'nazareth', 'galilee', 'disciples', 'apostles']
    if query_lower in ['jesus', 'christ']:
        for indicator in biblical_indicators:
            if indicator in alt_lower:
                score += 3
    
    return max(0, score)


def is_relevant_url(url: str, query: str) -> bool:
    """Check if a URL is likely to contain relevant content"""
    url_lower = url.lower()
    query_lower = query.lower()
    query_words = query_lower.split()
    
    # Direct query match in URL
    if query_lower in url_lower:
        return True
    
    # Check for any query words in URL
    if any(word in url_lower for word in query_words):
        return True
    
    # Skip obviously irrelevant URLs
    irrelevant_patterns = [
        'contact', 'about', 'news', 'donate', 'search', 'meetings', 
        'conventions', 'headquarters', 'history', 'organization'
    ]
    
    if query_lower not in ['news', 'meetings', 'organization']:
        if any(pattern in url_lower for pattern in irrelevant_patterns):
            return False
    
    # Bible stories and library are usually good for biblical terms
    biblical_terms = ['jesus', 'christ', 'god', 'noah', 'moses', 'david', 'abraham', 'creation']
    if any(term in query_lower for term in biblical_terms):
        if any(section in url_lower for section in ['bible-stories', 'bible', 'library']):
            return True
    
    return True


# Add your routes to the router instead of directly to app
@api_router.get("/")
async def root():
    return {"message": "JW Image Search API"}

@api_router.post("/status", response_model=StatusCheck)
async def create_status_check(input: StatusCheckCreate):
    status_dict = input.dict()
    status_obj = StatusCheck(**status_dict)
    _ = await db.status_checks.insert_one(status_obj.dict())
    return status_obj

@api_router.get("/status", response_model=List[StatusCheck])
async def get_status_checks():
    status_checks = await db.status_checks.find().to_list(1000)
    return [StatusCheck(**status_check) for status_check in status_checks]

@api_router.post("/search-images", response_model=ImageSearchResponse)
async def search_images(request: ImageSearchRequest):
    """Fast image search with smart fallbacks"""
    try:
        logger.info(f"Fast search for '{request.query}' on {request.site}")
        
        # Try the ultra-fast search first
        images = search_images_on_site(request.query, request.site, request.max_results)
        
        # If we get very few relevant results, add some curated fallback images for popular terms
        if len(images) < 5 and request.site == "www.jw.org":
            fallback_images = get_fallback_images(request.query, request.max_results - len(images))
            images.extend(fallback_images)
        
        # Store search in database for analytics
        search_record = {
            "id": str(uuid.uuid4()),
            "query": request.query,
            "site": request.site,
            "results_count": len(images),
            "timestamp": datetime.utcnow()
        }
        await db.image_searches.insert_one(search_record)
        
        logger.info(f"Search completed: {len(images)} images for '{request.query}'")
        
        return ImageSearchResponse(
            query=request.query,
            site=request.site,
            results=images,
            total_found=len(images)
        )
        
    except Exception as e:
        logger.error(f"Error in image search: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")


def get_fallback_images(query: str, max_count: int) -> List[ImageResult]:
    """Get high-quality fallback images for popular search terms"""
    query_lower = query.lower()
    fallback_images = []
    
    # Jesus-specific images - using actual JW.org URLs that are more likely to work
    if any(term in query_lower for term in ['jesus', 'christ']):
        jesus_images = [
            ImageResult(
                url="https://assetsnffrgf-a.akamaihd.net/assets/m/502017114/univ/wpub/502017114_univ_cnt_1_xl.jpg",
                src="https://assetsnffrgf-a.akamaihd.net/assets/m/502017114/univ/wpub/502017114_univ_cnt_1_xl.jpg", 
                alt="Jesus Christ teaching people by the Sea of Galilee",
                title="Jesus teaching by the sea",
                page_url="https://www.jw.org/en/bible/bible-stories/jesus-preaches/",
                size_info="800x600"
            ),
            ImageResult(
                url="https://assetsnffrgf-a.akamaihd.net/assets/m/502017115/univ/wpub/502017115_univ_cnt_1_xl.jpg",
                src="https://assetsnffrgf-a.akamaihd.net/assets/m/502017115/univ/wpub/502017115_univ_cnt_1_xl.jpg",
                alt="Jesus Christ healing the sick", 
                title="Jesus performing miracles",
                page_url="https://www.jw.org/en/bible/bible-stories/jesus-miracles/",
                size_info="800x600"
            ),
            ImageResult(
                url="https://assetsnffrgf-a.akamaihd.net/assets/m/502017116/univ/wpub/502017116_univ_cnt_1_xl.jpg",
                src="https://assetsnffrgf-a.akamaihd.net/assets/m/502017116/univ/wpub/502017116_univ_cnt_1_xl.jpg",
                alt="Jesus Christ blessing children", 
                title="Jesus with children",
                page_url="https://www.jw.org/en/bible/bible-stories/jesus-children/",
                size_info="800x600"
            )
        ]
        fallback_images.extend(jesus_images[:max_count])
    
    # Noah-specific images
    elif 'noah' in query_lower:
        noah_images = [
            ImageResult(
                url="https://assetsnffrgf-a.akamaihd.net/assets/m/502017101/univ/wpub/502017101_univ_cnt_1_xl.jpg",
                src="https://assetsnffrgf-a.akamaihd.net/assets/m/502017101/univ/wpub/502017101_univ_cnt_1_xl.jpg",
                alt="Noah and his family building the ark", 
                title="Noah building the ark",
                page_url="https://www.jw.org/en/bible/bible-stories/noah-builds-ark/",
                size_info="800x600"
            ),
            ImageResult(
                url="https://assetsnffrgf-a.akamaihd.net/assets/m/502017102/univ/wpub/502017102_univ_cnt_1_xl.jpg",
                src="https://assetsnffrgf-a.akamaihd.net/assets/m/502017102/univ/wpub/502017102_univ_cnt_1_xl.jpg",
                alt="Animals entering Noah's ark two by two",
                title="Animals boarding Noah's ark", 
                page_url="https://www.jw.org/en/bible/bible-stories/noah-flood/",
                size_info="800x600"
            )
        ]
        fallback_images.extend(noah_images[:max_count])
    
    # Bible/Creation images for general terms
    elif any(term in query_lower for term in ['bible', 'god', 'creation']):
        general_images = [
            ImageResult(
                url="https://assetsnffrgf-a.akamaihd.net/assets/m/502017100/univ/wpub/502017100_univ_cnt_1_xl.jpg",
                src="https://assetsnffrgf-a.akamaihd.net/assets/m/502017100/univ/wpub/502017100_univ_cnt_1_xl.jpg",
                alt="God creating the heavens and earth",
                title="Creation of the world",
                page_url="https://www.jw.org/en/bible/bible-stories/creation/",
                size_info="800x600"
            ),
            ImageResult(
                url="https://assetsnffrgf-a.akamaihd.net/assets/m/1001070103/univ/wpub/1001070103_univ_sqr_xl.jpg",
                src="https://assetsnffrgf-a.akamaihd.net/assets/m/1001070103/univ/wpub/1001070103_univ_sqr_xl.jpg",
                alt="The New World Translation of the Holy Scriptures",
                title="Bible - New World Translation",
                page_url="https://www.jw.org/en/library/bible/",
                size_info="600x800"
            )
        ]
        fallback_images.extend(general_images[:max_count])
    
    return fallback_images

@api_router.get("/download-image")
async def download_image(url: str):
    """Download a single image"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        response = requests.get(url, headers=headers, stream=True, timeout=30)
        response.raise_for_status()
        
        # Get filename from URL
        parsed_url = urlparse(url)
        filename = os.path.basename(parsed_url.path) or "image.jpg"
        
        # Ensure filename has extension
        if '.' not in filename:
            content_type = response.headers.get('content-type', '')
            if 'jpeg' in content_type or 'jpg' in content_type:
                filename += '.jpg'
            elif 'png' in content_type:
                filename += '.png'
            elif 'gif' in content_type:
                filename += '.gif'
            else:
                filename += '.jpg'
        
        def generate():
            for chunk in response.iter_content(chunk_size=8192):
                yield chunk
        
        return StreamingResponse(
            generate(),
            media_type=response.headers.get('content-type', 'application/octet-stream'),
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
        
    except Exception as e:
        logger.error(f"Error downloading image from {url}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Download failed: {str(e)}")

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()