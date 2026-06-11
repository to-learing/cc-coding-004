"""图片扫描与感知哈希计算模块"""

from __future__ import annotations

import os
from pathlib import Path
from dataclasses import dataclass, field
from collections import defaultdict

from PIL import Image
import imagehash


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}


@dataclass
class ImageInfo:
    path: Path
    size: int
    phash: imagehash.ImageHash | None = None
    dhash: imagehash.ImageHash | None = None


@dataclass
class DuplicateGroup:
    images: list[ImageInfo] = field(default_factory=list)

    @property
    def total_size(self) -> int:
        return sum(img.size for img in self.images)


def scan_images(directory: Path, recursive: bool = True) -> list[Path]:
    """扫描目录中的所有图片文件"""
    results = []
    if recursive:
        for root, _, files in os.walk(directory):
            for f in files:
                if Path(f).suffix.lower() in IMAGE_EXTENSIONS:
                    results.append(Path(root) / f)
    else:
        for f in directory.iterdir():
            if f.is_file() and f.suffix.lower() in IMAGE_EXTENSIONS:
                results.append(f)
    return results


def compute_hash(path: Path) -> ImageInfo | None:
    """计算单张图片的感知哈希"""
    try:
        img = Image.open(path)
        img = img.convert("RGB")
        ph = imagehash.phash(img, hash_size=16)
        dh = imagehash.dhash(img, hash_size=16)
        return ImageInfo(
            path=path,
            size=path.stat().st_size,
            phash=ph,
            dhash=dh,
        )
    except Exception:
        return None


def find_duplicates(
    images: list[ImageInfo], threshold: int = 10
) -> list[DuplicateGroup]:
    """根据感知哈希的汉明距离对图片进行分组，找出重复组"""
    groups: list[list[ImageInfo]] = []
    used = set()

    for i, img_a in enumerate(images):
        if i in used:
            continue
        group = [img_a]
        used.add(i)
        for j in range(i + 1, len(images)):
            if j in used:
                continue
            img_b = images[j]
            phash_dist = img_a.phash - img_b.phash
            dhash_dist = img_a.dhash - img_b.dhash
            avg_dist = (phash_dist + dhash_dist) / 2
            if avg_dist <= threshold:
                group.append(img_b)
                used.add(j)
        if len(group) > 1:
            groups.append(DuplicateGroup(images=group))

    groups.sort(key=lambda g: g.total_size, reverse=True)
    return groups
