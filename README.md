# MUFC NEWS（マンチェスター・ユナイテッド海外ニュース要約）

Sky Sports のマンチェスター・ユナイテッド最新英語ニュース（RSS）を Gemini API で日本語化し、スマホで見やすく表示する静的Webサイトです。GitHub Pages と GitHub Actions により無料で自動更新されます。

## ファイル構成

- `fetch_news.py`: Sky Sports RSS から最新10件を取得し、Gemini API で構造化日本語JSONを生成して `data/news.json` に保存
- `requirements.txt`: Python 依存パッケージ一覧
- `index.html` / `style.css` / `app.js`: スマホ最適化された赤・黒・白デザインのニュース一覧UI（アコーディオン詳細表示・ジャンル絞り込み対応）
- `data/news.json`: 自動生成されるニュースデータ
- `.github/workflows/update.yml`: 毎日 07:00 / 21:00（JST）および手動実行で自動更新する GitHub Actions ワークフロー

## 公開・自動更新のセットアップ手順

1. **GitHub リポジトリを作成してプッシュ**
   このフォルダの内容を GitHub のパブリック（または GitHub Pages 対応の）リポジトリへプッシュします。

2. **Gemini API キーを Secrets に登録**
   - [Google AI Studio](https://aistudio.google.com/apikey) で API キーを取得します。
   - GitHub リポジトリの **Settings → Secrets and variables → Actions → New repository secret** を開きます。
   - Name: `GEMINI_API_KEY`、Secret: 取得した API キーを登録します。

3. **GitHub Pages を有効化**
   - GitHub リポジトリの **Settings → Pages** を開きます。
   - Source で **Deploy from a branch**、Branch で `main` / `/ (root)` を選択して保存します。

4. **初回の手動実行**
   - リポジトリの **Actions → Update Man Utd News → Run workflow** を実行すると、`data/news.json` が最新記事で更新され、数分後に GitHub Pages へ反映されます。
