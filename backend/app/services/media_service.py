"""
Media service for handling photo and video uploads.
"""
from typing import Optional
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.time import utcnow


class MediaService:
    """Service for media storage and processing."""
    
    def __init__(self):
        self.s3_client = self._create_s3_client(settings.S3_ENDPOINT_URL)
        # Signed URLs embed the host, so they are signed for the address browsers use
        self.signing_client = self._create_s3_client(
            settings.S3_PUBLIC_ENDPOINT_URL or settings.S3_ENDPOINT_URL
        )
    
    def _create_s3_client(self, endpoint_url: Optional[str]):
        """Create S3 client with configuration."""
        config = Config(
            signature_version='s3v4',
            retries={'max_attempts': 3}
        )
        
        client_kwargs = {
            'config': config,
            'region_name': settings.S3_REGION
        }
        
        if endpoint_url:
            client_kwargs['endpoint_url'] = endpoint_url
        
        if settings.S3_ACCESS_KEY and settings.S3_SECRET_KEY:
            client_kwargs['aws_access_key_id'] = settings.S3_ACCESS_KEY
            client_kwargs['aws_secret_access_key'] = settings.S3_SECRET_KEY
        
        return boto3.client('s3', **client_kwargs)
    
    def generate_upload_url(
        self,
        media_id: uuid.UUID,
        content_type: str,
        expires_in: int = 3600
    ) -> tuple[str, str]:
        """Generate a pre-signed URL for direct upload to S3."""
        key = self._generate_key(media_id, content_type)
        
        url = self.signing_client.generate_presigned_url(
            'put_object',
            Params={
                'Bucket': settings.S3_BUCKET_NAME,
                'Key': key,
                'ContentType': content_type
            },
            ExpiresIn=expires_in
        )
        
        return url, key
    
    def generate_download_url(
        self,
        key: str,
        expires_in: int = 3600
    ) -> str:
        """Generate a pre-signed URL for downloading media."""
        return self.signing_client.generate_presigned_url(
            'get_object',
            Params={
                'Bucket': settings.S3_BUCKET_NAME,
                'Key': key
            },
            ExpiresIn=expires_in
        )
    
    async def get_uploaded_size(self, key: str) -> Optional[int]:
        """Size in bytes of a stored file, or None if it was never uploaded."""
        try:
            head = await run_in_threadpool(
                self.s3_client.head_object,
                Bucket=settings.S3_BUCKET_NAME,
                Key=key
            )
        except ClientError as e:
            if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return None
            raise
        return head["ContentLength"]
    
    async def delete_media(self, key: str) -> bool:
        """Delete media from S3."""
        try:
            self.s3_client.delete_object(
                Bucket=settings.S3_BUCKET_NAME,
                Key=key
            )
            return True
        except Exception:
            return False
    
    def _generate_key(self, media_id: uuid.UUID, content_type: str) -> str:
        """Generate a unique S3 key for media."""
        # Determine extension from content type
        extensions = {
            'image/jpeg': 'jpg',
            'image/png': 'png',
            'image/webp': 'webp',
            'video/mp4': 'mp4',
            'video/webm': 'webm',
            'video/quicktime': 'mov'
        }
        ext = extensions.get(content_type, 'bin')
        
        # Organize by date
        now = utcnow()
        date_path = now.strftime('%Y/%m/%d')
        
        return f"media/{date_path}/{media_id}.{ext}"
    
    def validate_file_type(self, content_type: str, media_type: str) -> bool:
        """Validate that content type is allowed."""
        if media_type == 'photo':
            return content_type in settings.ALLOWED_IMAGE_TYPES
        elif media_type == 'video':
            return content_type in settings.ALLOWED_VIDEO_TYPES
        return False
    
    def validate_file_size(self, size: int, media_type: str) -> bool:
        """Validate file size is within limits."""
        if media_type == 'photo':
            max_size = settings.MAX_IMAGE_SIZE_MB * 1024 * 1024
        elif media_type == 'video':
            max_size = settings.MAX_VIDEO_SIZE_MB * 1024 * 1024
        else:
            return False
        
        return size <= max_size


# Singleton instance
media_service = MediaService()
