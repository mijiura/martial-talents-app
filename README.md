# 武技タレント索引（Martial Talents v7.2）

BLACK PUDDING PRESS の Martial Talents（全3巻・334+）を、日本語訳つきで検索・参照できる静的Webアプリです。

## 使い方（いちばん簡単）

[`standalone.html`](standalone.html) をブラウザで開くだけです（オフライン可・ファイル共有可）。

## 機能

- タレント検索（日本語／英語）
- レベル・巻・柱・クラス（得意分野）・集中・お気に入りでの絞り込み
- お気に入り（ブラウザの localStorage）
- 原文（English）表示
- **基本ルール**ページ（胆力・レパートリー・成長表など）

## ファイル

| ファイル | 説明 |
|---|---|
| `standalone.html` | データ埋め込み済みの単体HTML（共有向け） |
| `index.html` | UI（`martial-talents-data.json` を読み込み） |
| `martial-talents-data.json` | タレント／ルールデータ |
| `build_data.py` | 日本語訳MDとPDFからデータを再生成 |

## データ再生成

親フォルダに日本語訳MDと抽出テキスト／PDFがある状態で:

```bash
python build_data.py
```

`martial-talents-data.json` と `standalone.html` が更新されます。

## 開発用ローカルサーバ

`index.html` を使う場合（JSONを fetch するため）:

```bash
python -m http.server
```

その後 http://localhost:8000 を開く。
