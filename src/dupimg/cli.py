"""命令行交互界面"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn
from rich.prompt import Prompt, Confirm
from rich import box

from dupimg.scanner import scan_images, compute_hash, find_duplicates, ImageInfo


console = Console()


def format_size(size_bytes: int) -> str:
    """将字节数转为人类可读格式"""
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


def display_group(group_idx: int, images: list[ImageInfo]) -> None:
    """展示一组重复图片"""
    table = Table(
        title=f"[bold]重复组 #{group_idx + 1}[/bold] ({len(images)} 张图片)",
        box=box.ROUNDED,
        show_lines=True,
    )
    table.add_column("序号", style="cyan", width=4)
    table.add_column("文件路径", style="white")
    table.add_column("文件大小", style="green", justify="right")

    for i, img in enumerate(images):
        table.add_row(str(i + 1), str(img.path), format_size(img.size))

    console.print(table)


def interactive_delete(groups: list) -> None:
    """交互式选择要删除的图片"""
    if not groups:
        console.print("[green]未发现重复图片！[/green]")
        return

    console.print(
        f"\n[bold yellow]共发现 {len(groups)} 组重复图片[/bold yellow]\n"
    )

    total_deleted = 0
    total_freed = 0

    for idx, group in enumerate(groups):
        display_group(idx, group.images)

        console.print(
            "\n[dim]操作选项: 输入要删除的序号(逗号分隔), "
            "'k' 保留最小文件删其余, 'K' 保留最大文件删其余, "
            "'s' 跳过, 'q' 退出[/dim]"
        )
        choice = Prompt.ask("请选择")

        if choice.lower() == "q":
            break
        if choice.lower() == "s":
            console.print("[dim]已跳过[/dim]\n")
            continue

        to_delete: list[ImageInfo] = []

        if choice.lower() == "k":
            sorted_imgs = sorted(group.images, key=lambda x: x.size)
            to_delete = sorted_imgs[1:]
        elif choice.upper() == "K" and choice == "K":
            sorted_imgs = sorted(group.images, key=lambda x: x.size, reverse=True)
            to_delete = sorted_imgs[1:]
        else:
            try:
                indices = [int(x.strip()) - 1 for x in choice.split(",")]
                for i in indices:
                    if 0 <= i < len(group.images):
                        to_delete.append(group.images[i])
                    else:
                        console.print(f"[red]序号 {i+1} 超出范围，已忽略[/red]")
            except ValueError:
                console.print("[red]输入无效，已跳过本组[/red]\n")
                continue

        if not to_delete:
            console.print("[dim]无需删除[/dim]\n")
            continue

        console.print("\n[bold red]即将删除以下文件：[/bold red]")
        for img in to_delete:
            console.print(f"  • {img.path} ({format_size(img.size)})")

        if Confirm.ask("\n[bold]确认删除？[/bold]", default=False):
            for img in to_delete:
                try:
                    img.path.unlink()
                    total_deleted += 1
                    total_freed += img.size
                    console.print(f"  [red]✗[/red] 已删除: {img.path}")
                except OSError as e:
                    console.print(f"  [red]删除失败: {img.path} ({e})[/red]")
        else:
            console.print("[dim]已取消删除[/dim]")

        console.print()

    console.print(
        f"\n[bold green]完成！共删除 {total_deleted} 个文件，"
        f"释放空间 {format_size(total_freed)}[/bold green]"
    )


def main():
    parser = argparse.ArgumentParser(
        prog="dupimg",
        description="扫描文件夹中的重复图片（支持改名、压缩后的重复检测）",
    )
    parser.add_argument(
        "directory",
        type=Path,
        help="要扫描的目标文件夹路径",
    )
    parser.add_argument(
        "-t", "--threshold",
        type=int,
        default=10,
        help="感知哈希的相似度阈值，越小越严格 (默认: 10)",
    )
    parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="不递归扫描子文件夹",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅展示重复组，不进入删除交互",
    )

    args = parser.parse_args()

    directory = args.directory.resolve()
    if not directory.is_dir():
        console.print(f"[red]错误: '{directory}' 不是有效的文件夹[/red]")
        sys.exit(1)

    console.print(f"[bold]正在扫描: {directory}[/bold]\n")

    image_paths = scan_images(directory, recursive=not args.no_recursive)
    if not image_paths:
        console.print("[yellow]未找到任何图片文件[/yellow]")
        sys.exit(0)

    console.print(f"找到 [cyan]{len(image_paths)}[/cyan] 张图片，正在计算哈希...\n")

    image_infos: list[ImageInfo] = []
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        console=console,
    ) as progress:
        task = progress.add_task("计算感知哈希", total=len(image_paths))
        for path in image_paths:
            info = compute_hash(path)
            if info:
                image_infos.append(info)
            progress.advance(task)

    console.print(f"\n成功处理 [cyan]{len(image_infos)}[/cyan] 张图片，正在比对...\n")

    groups = find_duplicates(image_infos, threshold=args.threshold)

    if args.dry_run:
        if not groups:
            console.print("[green]未发现重复图片！[/green]")
        else:
            console.print(
                f"[bold yellow]共发现 {len(groups)} 组重复图片[/bold yellow]\n"
            )
            for idx, group in enumerate(groups):
                display_group(idx, group.images)
    else:
        interactive_delete(groups)


if __name__ == "__main__":
    main()
