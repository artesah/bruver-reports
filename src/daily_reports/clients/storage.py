import asyncio
from datetime import date
from functools import cache

import boto3

from daily_reports.config import settings

LINK_SECONDS = 3600


@cache
def client():
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url or None,
        region_name=settings.s3_region or None,
        aws_access_key_id=settings.s3_access_key_id or None,
        aws_secret_access_key=settings.s3_secret_access_key or None,
    )


def enabled() -> bool:
    return bool(settings.s3_bucket)


def voice_key(day: date, employee_id: int, fragment_id: int) -> str:
    parts = [settings.s3_prefix.strip("/"), "voice", day.isoformat(), str(employee_id)]
    return "/".join(part for part in parts if part) + f"/{fragment_id}.ogg"


async def upload(key: str, data: bytes, content_type: str) -> None:
    await asyncio.to_thread(
        client().put_object,
        Bucket=settings.s3_bucket,
        Key=key,
        Body=data,
        ContentType=content_type,
    )


def link(key: str) -> str:
    return client().generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.s3_bucket, "Key": key},
        ExpiresIn=LINK_SECONDS,
    )
