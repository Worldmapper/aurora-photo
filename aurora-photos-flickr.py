import flickrapi
import pandas as pd
import time
import logging
import geopandas as gpd
from shapely.geometry import Point
from datetime import datetime, timedelta

# Set up logging
logging.basicConfig(
    filename='flickr_scraper_aurora_YYYY.log',
    filemode='a',  # Append to file
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# Also print to console
console = logging.StreamHandler()
console.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
console.setFormatter(formatter)
logging.getLogger('').addHandler(console)

start_time = time.time()

# Flickr API credentials
api_key = 'APIKEY'
api_secret = 'APISECRET'

# Settings
search_tag = 'aurora'
per_page = 500  # Max per API
sleep_between_requests = 1.0  # seconds (rate limit safety)
sleep_between_info_calls = 0.2  # seconds

# Date range to search (adjust as needed)
start_date = datetime(YYYY, 1, 1)
end_date = datetime(YYYY, 12, 31)

# Initialise API
flickr = flickrapi.FlickrAPI(api_key, api_secret, format='parsed-json')

# --- NEW: get total counts before scraping ---------------------------------

# 1) Total photos on Flickr with this tag (no other filters)
resp_total_all = flickr.photos.search(
    tags=search_tag,
    per_page=1,
    page=1
)
total_tag_all = int(resp_total_all['photos']['total'])
logging.info(f"📊 Total photos on Flickr with tag '{search_tag}': {total_tag_all}")

# 2) Total photos with this tag AND within date range AND has_geo=1
min_taken_global = start_date.strftime('%Y-%m-%d')
max_taken_global = end_date.strftime('%Y-%m-%d')

resp_total_range = flickr.photos.search(
    tags=search_tag,
    has_geo=1,
    per_page=1,
    page=1,
    min_taken_date=min_taken_global,
    max_taken_date=max_taken_global
)
total_tag_range = int(resp_total_range['photos']['total'])
logging.info(
    f"📊 Photos with tag '{search_tag}' between "
    f"{min_taken_global} and {max_taken_global} (has_geo=1): {total_tag_range}"
)

# ---------------------------------------------------------------------------

# Prepare results
data = []
total_photos_collected = 0

# Loop over monthly chunks
current_date = start_date
while current_date < end_date:
    next_date = min(current_date + timedelta(days=31), end_date)
    min_taken_date = current_date.strftime('%Y-%m-%d')
    max_taken_date = next_date.strftime('%Y-%m-%d')
    logging.info(f"🔍 Searching photos taken between {min_taken_date} and {max_taken_date}")

    page = 1
    while True:
        logging.info(f"📄 Fetching page {page}...")
        try:
            result = flickr.photos.search(
                tags=search_tag,
                has_geo=1,
                extras='geo,date_taken,owner_name,url_o',
                per_page=per_page,
                page=page,
                min_taken_date=min_taken_date,
                max_taken_date=max_taken_date,
            )

            photos = result['photos']['photo']
            if not photos:
                break  # no more results

            for photo in photos:
                try:
                    photo_id = photo['id']
                    lat = photo.get('latitude')
                    lon = photo.get('longitude')
                    date_taken = photo.get('datetaken')
                    year_taken = date_taken[:4] if date_taken else None
                    username = photo.get('ownername')
                    photo_url = f"https://www.flickr.com/photos/{photo['owner']}/{photo_id}"

                    # Get full tag list
                    info = flickr.photos.getInfo(photo_id=photo_id)
                    tags = info['photo']['tags']['tag']
                    tag_list = [tag['raw'] for tag in tags]
                    tag_string = ', '.join(tag_list)

                    data.append({
                        'X': lon,
                        'Y': lat,
                        'Date Taken': date_taken,
                        'Year': year_taken,
                        'Username': username,
                        'Photo URL': photo_url,
                        'Tags': tag_string
                    })

                    total_photos_collected += 1
                    if total_photos_collected % 100 == 0:
                        logging.info(f"📸 Processed {total_photos_collected} photos so far...")

                    time.sleep(sleep_between_info_calls)

                except Exception as e:
                    logging.error(f"Error processing photo {photo.get('id', 'unknown')}: {e}")
                    continue

            page += 1
            time.sleep(sleep_between_requests)

            # Stop if we reached last page
            if page > result['photos']['pages']:
                break

        except Exception as e:
            logging.error(f"⚠️ Error on page {page}: {e}")
            break

    current_date = next_date

# Save results
df = pd.DataFrame(data)
df.to_csv('flickr_all_photos_with_tags_aurora_YYYY.csv', index=False)

# Convert coordinates to floats (if not already)
df['X'] = pd.to_numeric(df['X'], errors='coerce')
df['Y'] = pd.to_numeric(df['Y'], errors='coerce')

# Drop rows without valid coordinates
df_geo = df.dropna(subset=['X', 'Y']).copy()

# Create Point geometries
geometry = [Point(float(x), float(y)) for x, y in zip(df_geo['X'], df_geo['Y'])]
gdf = gpd.GeoDataFrame(df_geo, geometry=geometry, crs='EPSG:4326')

# Save as GeoJSON
gdf.to_file('flickr_photos_aurora_YYYY.geojson', driver='GeoJSON')
logging.info("🌍 Saved GeoJSON as 'flickr_photos_aurora_YYYY.geojson'")

# Optionally: save as Shapefile or GeoPackage
# gdf.to_file('flickr_photos.shp')  # Shapefile
gdf.to_file('flickr_photos_aurora_YYYY.gpkg', layer='photos', driver='GPKG')  # GeoPackage

logging.info(f"✅ Finished. Total photos collected: {total_photos_collected}")
logging.info(f"📁 Saved to 'flickr_all_photos_with_tags_aurora_YYYY.csv'")

elapsed = time.time() - start_time
logging.info(f"⏱️ Elapsed time: {elapsed/60:.2f} minutes")