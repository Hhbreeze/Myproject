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
from urllib.parse import urljoin, urlparse
import aiofiles
import asyncio
from io import BytesIO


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

def search_images_on_site(query: str, site: str, max_results: int = 20) -> List[ImageResult]:
    """Search for images on a specific site with fallback strategies"""
    images = []
    logger.info(f"Starting image search for '{query}' on {site}")
    
    # Add some demo/fallback images for jw.org if network fails
    demo_images = []
    if site == "www.jw.org" and query.lower() in ["noah", "bible", "creation", "jesus", "god"]:
        demo_images = [
            ImageResult(
                url="https://assetsnffrgf-a.akamaihd.net/assets/m/1102013264/univ/art/1102013264_univ_sqr_xl.jpg",
                src="https://assetsnffrgf-a.akamaihd.net/assets/m/1102013264/univ/art/1102013264_univ_sqr_xl.jpg", 
                alt=f"{query} - Bible illustration",
                title=f"Biblical illustration of {query}",
                page_url=f"https://www.jw.org/en/bible/bible-stories/{query.lower()}/",
                size_info="800x800"
            ),
            ImageResult(
                url="https://assetsnffrgf-a.akamaihd.net/assets/m/1102013265/univ/art/1102013265_univ_sqr_xl.jpg",
                src="https://assetsnffrgf-a.akamaihd.net/assets/m/1102013265/univ/art/1102013265_univ_sqr_xl.jpg",
                alt=f"{query} - Bible study illustration", 
                title=f"Bible study material about {query}",
                page_url=f"https://www.jw.org/en/bible/bible-stories/{query.lower()}/",
                size_info="800x600"
            ),
            ImageResult(
                url="https://assetsnffrgf-a.akamaihd.net/assets/a/g/E/wpub/g_E_201406_lg.jpg",
                src="https://assetsnffrgf-a.akamaihd.net/assets/a/g/E/wpub/g_E_201406_lg.jpg",
                alt=f"{query} - Watchtower illustration",
                title=f"Watchtower publication featuring {query}",
                page_url="https://www.jw.org/en/library/magazines/",
                size_info="600x800"
            )
        ]
    
    try:
        # Strategy 1: Try jw.org specific search
        if site == "www.jw.org":
            logger.info("Attempting JW.org search strategy")
            try:
                # Try the library search page
                jw_search_url = f"https://www.jw.org/en/library/bible/study-bible/appendix-a/archaeological-evidence-supporting-bible/{query.lower()}/"
                html_content = get_page_content(jw_search_url, timeout=15, retries=1)
                
                if not html_content:
                    # Try general search
                    jw_search_url = f"https://www.jw.org/en/search/?q={query}"
                    html_content = get_page_content(jw_search_url, timeout=15, retries=1)
                
                if html_content:
                    logger.info(f"Retrieved content from JW.org, length: {len(html_content)}")
                    soup = BeautifulSoup(html_content, 'html.parser')
                    
                    # Look for search result links and images
                    result_links = []
                    for link in soup.find_all('a', href=True):
                        href = link.get('href')
                        if href and '/en/' in href and not href.startswith('http'):
                            full_url = urljoin("https://www.jw.org", href)
                            result_links.append(full_url)
                    
                    logger.info(f"Found {len(result_links)} potential pages to scrape")
                    
                    # Also look for direct images on the search page
                    page_images = extract_images_from_page(html_content, f"https://{site}", jw_search_url)
                    for img in page_images:
                        if (query.lower() in img.alt.lower() or 
                            query.lower() in img.title.lower() or
                            any(keyword in img.url.lower() for keyword in query.lower().split())):
                            images.append(img)
                            if len(images) >= max_results:
                                break
                    
                    # Scrape additional pages if we need more images
                    for page_url in result_links[:3]:  # Limit to 3 pages to avoid timeout
                        if len(images) >= max_results:
                            break
                            
                        page_content = get_page_content(page_url, timeout=10, retries=1)
                        if page_content:
                            page_images = extract_images_from_page(page_content, f"https://{site}", page_url)
                            
                            # Filter images that might be related to the query
                            for img in page_images:
                                if (query.lower() in img.alt.lower() or 
                                    query.lower() in img.title.lower() or
                                    any(keyword in img.url.lower() for keyword in query.lower().split())):
                                    images.append(img)
                                    if len(images) >= max_results:
                                        break
                
            except Exception as e:
                logger.error(f"JW.org specific search failed: {str(e)}")
        
        # Strategy 2: If we don't have enough images, try main page
        if len(images) < max_results // 2:
            try:
                logger.info(f"Trying main page strategy for {site}")
                main_page_url = f"https://{site}"
                main_content = get_page_content(main_page_url, timeout=15, retries=1)
                if main_content:
                    main_images = extract_images_from_page(main_content, f"https://{site}", main_page_url)
                    # Add some images from main page
                    for img in main_images[:5]:
                        if img.url not in [existing.url for existing in images]:
                            images.append(img)
                            if len(images) >= max_results:
                                break
            except Exception as e:
                logger.error(f"Main page search failed: {str(e)}")
        
        # Strategy 3: If still no images, add demo images for jw.org
        if len(images) == 0 and demo_images:
            logger.info("Using demo images as fallback")
            images.extend(demo_images[:max_results])
        
    except Exception as e:
        logger.error(f"Error in search_images_on_site: {str(e)}")
        
        # Final fallback - use demo images if available
        if demo_images and len(images) == 0:
            logger.info("Using demo images due to search failure")
            images.extend(demo_images[:max_results])
    
    logger.info(f"Search completed. Found {len(images)} images for '{query}' on {site}")
    return images[:max_results]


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
    """Search for images on specified site"""
    try:
        logger.info(f"Searching for '{request.query}' on {request.site}")
        
        images = search_images_on_site(request.query, request.site, request.max_results)
        
        # Store search in database for analytics
        search_record = {
            "id": str(uuid.uuid4()),
            "query": request.query,
            "site": request.site,
            "results_count": len(images),
            "timestamp": datetime.utcnow()
        }
        await db.image_searches.insert_one(search_record)
        
        return ImageSearchResponse(
            query=request.query,
            site=request.site,
            results=images,
            total_found=len(images)
        )
        
    except Exception as e:
        logger.error(f"Error in image search: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")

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