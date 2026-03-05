"""Vercel エントリーポイント — Flask アプリを WSGI ハンドラとして公開する"""
import sys
from pathlib import Path

# scripts/ を import パスに追加
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from web_app import app  # noqa: F401  (Vercel はこの `app` を WSGI ハンドラとして使用)
