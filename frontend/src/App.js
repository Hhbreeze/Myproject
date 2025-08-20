import React, { useState, useEffect } from "react";
import "./App.css";
import axios from "axios";
import { Search, Download, ExternalLink, Globe, Image as ImageIcon, CheckCircle2, X } from "lucide-react";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "./components/ui/card";
import { Badge } from "./components/ui/badge";
import { Checkbox } from "./components/ui/checkbox";
import { Label } from "./components/ui/label";
import { Alert, AlertDescription } from "./components/ui/alert";
import { Progress } from "./components/ui/progress";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

function App() {
  const [searchQuery, setSearchQuery] = useState("");
  const [searchSite, setSearchSite] = useState("www.jw.org");
  const [isSearching, setIsSearching] = useState(false);
  const [searchResults, setSearchResults] = useState([]);
  const [selectedImages, setSelectedImages] = useState(new Set());
  const [downloadProgress, setDownloadProgress] = useState(0);
  const [isDownloading, setIsDownloading] = useState(false);
  const [alert, setAlert] = useState(null);

  const showAlert = (message, type = "info") => {
    setAlert({ message, type });
    setTimeout(() => setAlert(null), 5000);
  };

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!searchQuery.trim()) {
      showAlert("Please enter a search term", "error");
      return;
    }

    setIsSearching(true);
    setSearchResults([]);
    setSelectedImages(new Set());
    
    try {
      const response = await axios.post(`${API}/search-images`, {
        query: searchQuery.trim(),
        site: searchSite,
        max_results: 30  // Reduced for faster, more relevant results
      }, {
        timeout: 20000  // 20 second timeout instead of default
      });

      setSearchResults(response.data.results || []);
      showAlert(`Found ${response.data.results?.length || 0} images for "${searchQuery}"`, "success");
    } catch (error) {
      console.error("Search error:", error);
      showAlert("Search failed. Please check your connection and try again.", "error");
    } finally {
      setIsSearching(false);
    }
  };

  const toggleImageSelection = (imageId) => {
    const newSelected = new Set(selectedImages);
    if (newSelected.has(imageId)) {
      newSelected.delete(imageId);
    } else {
      newSelected.add(imageId);
    }
    setSelectedImages(newSelected);
  };

  const selectAllImages = () => {
    if (selectedImages.size === searchResults.length) {
      setSelectedImages(new Set());
    } else {
      setSelectedImages(new Set(searchResults.map(img => img.id)));
    }
  };

  const downloadSelectedImages = async () => {
    if (selectedImages.size === 0) {
      showAlert("Please select at least one image to download", "error");
      return;
    }

    setIsDownloading(true);
    setDownloadProgress(0);
    
    const selectedImageData = searchResults.filter(img => selectedImages.has(img.id));
    let downloaded = 0;

    try {
      for (const image of selectedImageData) {
        try {
          const response = await axios.get(`${API}/download-image?url=${encodeURIComponent(image.url)}`, {
            responseType: 'blob'
          });

          // Create download link
          const blob = new Blob([response.data]);
          const downloadUrl = window.URL.createObjectURL(blob);
          const link = document.createElement('a');
          link.href = downloadUrl;
          
          // Get filename from Content-Disposition header or use a default
          const contentDisposition = response.headers['content-disposition'];
          let filename = 'image.jpg';
          if (contentDisposition) {
            const filenameMatch = contentDisposition.match(/filename="(.+)"/);
            if (filenameMatch) {
              filename = filenameMatch[1];
            }
          } else {
            // Generate filename from image alt or title
            const name = image.alt || image.title || searchQuery || 'image';
            const cleanName = name.replace(/[^a-zA-Z0-9]/g, '_').substring(0, 50);
            filename = `${cleanName}_${downloaded + 1}.jpg`;
          }
          
          link.download = filename;
          document.body.appendChild(link);
          link.click();
          window.URL.revokeObjectURL(downloadUrl);
          document.body.removeChild(link);

          downloaded++;
          setDownloadProgress((downloaded / selectedImageData.length) * 100);
          
          // Small delay between downloads to prevent overwhelming the server
          await new Promise(resolve => setTimeout(resolve, 500));
          
        } catch (error) {
          console.error(`Failed to download image ${image.url}:`, error);
        }
      }

      showAlert(`Successfully downloaded ${downloaded} out of ${selectedImageData.length} images`, "success");
      setSelectedImages(new Set());
      
    } catch (error) {
      console.error("Download error:", error);
      showAlert("Download failed. Please try again.", "error");
    } finally {
      setIsDownloading(false);
      setDownloadProgress(0);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 to-blue-50">
      {/* Header */}
      <header className="bg-white shadow-sm border-b">
        <div className="max-w-7xl mx-auto px-4 py-6">
          <div className="flex items-center space-x-3">
            <div className="p-2 bg-blue-600 rounded-lg">
              <ImageIcon className="h-6 w-6 text-white" />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-gray-900">JW Image Explorer</h1>
              <p className="text-gray-600">Search and download images from JW.org and other sites</p>
            </div>
          </div>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-4 py-8">
        {/* Alert */}
        {alert && (
          <Alert className={`mb-6 ${alert.type === 'error' ? 'border-red-500 bg-red-50' : alert.type === 'success' ? 'border-green-500 bg-green-50' : 'border-blue-500 bg-blue-50'}`}>
            <AlertDescription className={alert.type === 'error' ? 'text-red-700' : alert.type === 'success' ? 'text-green-700' : 'text-blue-700'}>
              {alert.message}
            </AlertDescription>
          </Alert>
        )}

        {/* Search Form */}
        <Card className="mb-8">
          <CardHeader>
            <CardTitle className="flex items-center space-x-2">
              <Search className="h-5 w-5" />
              <span>Search Images</span>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSearch} className="space-y-4">
              <div className="flex flex-col sm:flex-row space-y-2 sm:space-y-0 sm:space-x-4">
                <div className="flex-1">
                  <Label htmlFor="search">Search Term</Label>
                  <Input
                    id="search"
                    type="text"
                    placeholder="e.g., Noah, Creation, Bible study, Jesus, God..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="mt-1"
                  />
                </div>
                <div className="sm:w-64">
                  <Label htmlFor="site">Website</Label>
                  <Input
                    id="site"
                    type="text"
                    value={searchSite}
                    onChange={(e) => setSearchSite(e.target.value)}
                    className="mt-1"
                    placeholder="www.jw.org"
                  />
                </div>
              </div>
              <Button 
                type="submit" 
                disabled={isSearching || !searchQuery.trim()}
                className="w-full sm:w-auto bg-blue-600 hover:bg-blue-700"
              >
                {isSearching ? (
                  <>
                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                    Searching...
                  </>
                ) : (
                  <>
                    <Search className="h-4 w-4 mr-2" />
                    Search Images
                  </>
                )}
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Results Section */}
        {searchResults.length > 0 && (
          <>
            {/* Selection Controls */}
            <Card className="mb-6">
              <CardContent className="pt-6">
                <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center space-y-4 sm:space-y-0">
                  <div className="flex items-center space-x-4">
                    <Button
                      variant="outline"
                      onClick={selectAllImages}
                      className="flex items-center space-x-2"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      <span>
                        {selectedImages.size === searchResults.length ? 'Deselect All' : 'Select All'}
                      </span>
                    </Button>
                    <Badge variant="secondary">
                      {selectedImages.size} of {searchResults.length} selected
                    </Badge>
                  </div>
                  
                  {selectedImages.size > 0 && (
                    <Button 
                      onClick={downloadSelectedImages}
                      disabled={isDownloading}
                      className="bg-green-600 hover:bg-green-700"
                    >
                      {isDownloading ? (
                        <>
                          <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                          Downloading...
                        </>
                      ) : (
                        <>
                          <Download className="h-4 w-4 mr-2" />
                          Download Selected ({selectedImages.size})
                        </>
                      )}
                    </Button>
                  )}
                </div>
                
                {isDownloading && downloadProgress > 0 && (
                  <div className="mt-4">
                    <Progress value={downloadProgress} className="w-full" />
                    <p className="text-sm text-gray-600 mt-2">
                      Downloading... {Math.round(downloadProgress)}%
                    </p>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Image Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-4">
              {searchResults.map((image) => (
                <Card key={image.id} className="group hover:shadow-lg transition-shadow">
                  <CardContent className="p-4">
                    <div className="relative">
                      <img
                        src={image.url}
                        alt={image.alt || 'Image'}
                        className="w-full h-48 object-cover rounded-md border"
                        loading="lazy"
                        onError={(e) => {
                          e.target.src = 'data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjIwMCIgdmlld0JveD0iMCAwIDIwMCAyMDAiIGZpbGw9Im5vbmUiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+CjxyZWN0IHdpZHRoPSIyMDAiIGhlaWdodD0iMjAwIiBmaWxsPSIjRjNGNEY2Ii8+CjxwYXRoIGQ9Ik04MCA4MEgxMjBWMTIwSDgwVjgwWiIgZmlsbD0iIzlDQTNBRiIvPgo8L3N2Zz4K';
                        }}
                      />
                      
                      {/* Selection Checkbox */}
                      <div className="absolute top-2 left-2">
                        <Checkbox
                          checked={selectedImages.has(image.id)}
                          onCheckedChange={() => toggleImageSelection(image.id)}
                          className="bg-white shadow-md"
                        />
                      </div>
                      
                      {/* External Link */}
                      <div className="absolute top-2 right-2">
                        <Button
                          variant="outline"
                          size="sm"
                          className="bg-white shadow-md h-8 w-8 p-0"
                          onClick={() => window.open(image.page_url, '_blank')}
                        >
                          <ExternalLink className="h-3 w-3" />
                        </Button>
                      </div>
                    </div>
                    
                    <div className="mt-3 space-y-2">
                      {image.alt && (
                        <p className="text-sm text-gray-700 line-clamp-2">{image.alt}</p>
                      )}
                      {image.size_info && (
                        <Badge variant="outline" className="text-xs">
                          {image.size_info}
                        </Badge>
                      )}
                      <div className="flex items-center text-xs text-gray-500">
                        <Globe className="h-3 w-3 mr-1" />
                        <span className="truncate">{searchSite}</span>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          </>
        )}

        {/* Empty State */}
        {!isSearching && searchResults.length === 0 && searchQuery && (
          <Card>
            <CardContent className="text-center py-12">
              <ImageIcon className="h-12 w-12 text-gray-400 mx-auto mb-4" />
              <h3 className="text-lg font-semibold text-gray-900 mb-2">No images found</h3>
              <p className="text-gray-600">Try searching with different keywords or check the website URL.</p>
            </CardContent>
          </Card>
        )}
      </div>

      {/* Footer */}
      <footer className="bg-white border-t mt-12">
        <div className="max-w-7xl mx-auto px-4 py-6 text-center text-gray-600">
          <p>JW Image Explorer - Search and download images from JW.org and other websites</p>
        </div>
      </footer>
    </div>
  );
}

export default App;