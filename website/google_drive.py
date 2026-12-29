import json
import warnings
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image, UnidentifiedImageError
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile


MAX_GALLERY_IMAGES = 20
MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024
MAX_IMPORT_SIZE_BYTES = 50 * 1024 * 1024
GOOGLE_DRIVE_API_URL = 'https://www.googleapis.com/drive/v3/files'


class DriveFolderImportError(Exception):
    pass


class GoogleDriveRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        parsed_url = urlsplit(new_url)
        hostname = (parsed_url.hostname or '').lower()
        is_google_host = (
            hostname == 'googleapis.com'
            or hostname.endswith('.googleapis.com')
            or hostname == 'google.com'
            or hostname.endswith('.google.com')
            or hostname == 'googleusercontent.com'
            or hostname.endswith('.googleusercontent.com')
        )
        if parsed_url.scheme != 'https' or not is_google_host:
            raise DriveFolderImportError('Google Drive returned an unsafe download redirect.')
        return super().redirect_request(request, response, code, message, headers, new_url)


def open_google_url(request, timeout):
    return build_opener(GoogleDriveRedirectHandler()).open(request, timeout=timeout)


def get_google_drive_folder_id(folder_url):
    parsed_url = urlsplit(folder_url)
    if parsed_url.scheme != 'https' or parsed_url.hostname != 'drive.google.com':
        raise DriveFolderImportError('Enter a Google Drive folder link.')

    path_parts = parsed_url.path.strip('/').split('/')
    if len(path_parts) == 3 and path_parts[0] == 'drive' and path_parts[1] == 'folders':
        folder_id = path_parts[2]
    elif (
        len(path_parts) == 5
        and path_parts[0] == 'drive'
        and path_parts[1] == 'u'
        and path_parts[2].isdigit()
        and path_parts[3] == 'folders'
    ):
        folder_id = path_parts[4]
    else:
        raise DriveFolderImportError('Enter a Google Drive folder link, not a file link.')

    if not folder_id or not all(character.isalnum() or character in '_-' for character in folder_id):
        raise DriveFolderImportError('The Google Drive folder link is not valid.')
    return folder_id


def _google_api_request(params, max_response_bytes, endpoint=GOOGLE_DRIVE_API_URL, headers=None):
    request_headers = {'User-Agent': 'PyDataKampala/1.0'}
    if headers:
        request_headers.update(headers)
    url = f'{endpoint}?{urlencode(params)}'
    request = Request(url, headers=request_headers)
    try:
        with open_google_url(request, timeout=20) as response:
            data = response.read(max_response_bytes + 1)
    except HTTPError as error:
        if error.code == 403 or error.code == 404:
            raise DriveFolderImportError(
                'Google Drive could not access that folder. Confirm the folder is shared as "Anyone with the link" '
                '(Viewer) and that the Drive API key is enabled.'
            ) from error
        raise DriveFolderImportError('Google Drive could not provide the requested files.') from error
    except (URLError, TimeoutError) as error:
        raise DriveFolderImportError('Google Drive could not be reached. Please try again.') from error

    if len(data) > max_response_bytes:
        raise DriveFolderImportError('Google Drive returned an unexpectedly large response.')
    return data


def _list_folder_images(folder_id, api_key, folder_resource_key=''):
    params = {
        'key': api_key,
        'q': f"'{folder_id}' in parents and mimeType contains 'image/' and trashed = false",
        'pageSize': MAX_GALLERY_IMAGES + 1,
        'supportsAllDrives': 'true',
        'includeItemsFromAllDrives': 'true',
        'fields': 'nextPageToken,files(id,name,mimeType,size,resourceKey)',
    }
    headers = {}
    if folder_resource_key:
        headers['X-Goog-Drive-Resource-Keys'] = f'{folder_id}/{folder_resource_key}'
    try:
        result = json.loads(_google_api_request(
            params,
            2 * 1024 * 1024,
            headers=headers,
        ).decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DriveFolderImportError('Google Drive returned an invalid folder listing.') from error

    if not isinstance(result, dict) or not isinstance(result.get('files', []), list):
        raise DriveFolderImportError('Google Drive returned an invalid folder listing.')
    files = result.get('files', [])
    if result.get('nextPageToken') or len(files) > MAX_GALLERY_IMAGES:
        raise DriveFolderImportError(
            f'The folder has more than {MAX_GALLERY_IMAGES} images. Split it into smaller folders.'
        )
    if not files:
        raise DriveFolderImportError('No images were found in that Google Drive folder.')
    return files


def _validated_image(upload_name, data):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                image_format = image.format
                image.verify()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, UnidentifiedImageError) as error:
        raise DriveFolderImportError(
            f'"{upload_name}" is not a supported image or exceeds the safe image size.'
        ) from error

    extensions = {
        'JPEG': ('jpg', 'image/jpeg'),
        'PNG': ('png', 'image/png'),
        'GIF': ('gif', 'image/gif'),
        'WEBP': ('webp', 'image/webp'),
    }
    if image_format not in extensions:
        raise DriveFolderImportError(f'"{upload_name}" is not a supported gallery image.')

    extension, content_type = extensions[image_format]
    name = upload_name.replace('\\', '/').rsplit('/', 1)[-1].strip()
    stem = name.rsplit('.', 1)[0] if '.' in name else name
    safe_name = f'{stem or "gallery-image"}.{extension}'
    return SimpleUploadedFile(safe_name, data, content_type=content_type)


def download_public_drive_folder_images(folder_url):
    api_key = getattr(settings, 'GOOGLE_DRIVE_API_KEY', '')
    if not api_key:
        raise DriveFolderImportError(
            'Google Drive folder import is not configured. Set GOOGLE_DRIVE_API_KEY to enable it.'
        )

    folder_id = get_google_drive_folder_id(folder_url)
    folder_resource_key = parse_qs(urlsplit(folder_url).query).get('resourcekey', [''])[0]
    if folder_resource_key and not all(
        character.isalnum() or character in '_-' for character in folder_resource_key
    ):
        raise DriveFolderImportError('The Google Drive folder link has an invalid resource key.')
    files = _list_folder_images(folder_id, api_key, folder_resource_key)
    uploads = []
    total_size = 0

    for drive_file in files:
        file_id = drive_file.get('id')
        filename = drive_file.get('name') or 'gallery-image'
        if not file_id or not all(character.isalnum() or character in '_-' for character in file_id):
            raise DriveFolderImportError('Google Drive returned an invalid image reference.')

        try:
            expected_size = int(drive_file.get('size', 0))
        except (TypeError, ValueError) as error:
            raise DriveFolderImportError('Google Drive returned an invalid image size.') from error
        if expected_size > MAX_IMAGE_SIZE_BYTES:
            raise DriveFolderImportError(f'"{filename}" exceeds the 10 MB per-image limit.')

        response_data = _google_api_request({
            'key': api_key,
            'alt': 'media',
            'supportsAllDrives': 'true',
        }, MAX_IMAGE_SIZE_BYTES, endpoint=f'{GOOGLE_DRIVE_API_URL}/{file_id}', headers={
            'X-Goog-Drive-Resource-Keys': f'{file_id}/{drive_file["resourceKey"]}',
        } if drive_file.get('resourceKey') else None)
        total_size += len(response_data)
        if total_size > MAX_IMPORT_SIZE_BYTES:
            raise DriveFolderImportError('The folder exceeds the 50 MB total import limit.')
        uploads.append(_validated_image(filename, response_data))

    return uploads
