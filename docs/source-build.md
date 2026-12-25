# ソースから使う・ビルドする / Building from source

OpenShot PixVerse Edition（非公式フォーク）はGPLv3以降です。ソースを使いたい人は、用途に応じて3つの経路があります。

## 1. 既存のOpenShotにadd-onだけ入れる（ドロップイン）

公式OpenShot 4.3.xを既に使っている人向け。インストーラがモジュール2点をコピーし、`windows/main_window.py`へアンカー照合付きパッチを当てます。アンカーが一致しなければ何も変更せず中止し、バックアップから戻せます。

- インストーラと手順: `tools/pixverse-addon/`（配布zip同梱の `install.py` / `install.bat` / `install.sh`）
- 手動で入れる場合: `src/windows/pixverse_generate.py` と `src/classes/pixverse_client.py` をOpenShotのsrc配下へコピーし、main_window.pyへGenerateメニュー項目を追加（パッチ内容は `.github/scripts/apply_pixverse_edition.py` が正本）

## 2. フォークのソースから直接動かす

```bash
git clone -b pixverse-generate-prototype https://github.com/daywalkerjp-pixel/openshot-qt.git
cd openshot-qt
# libopenshot / libopenshot-audio / PyQt等の依存はupstreamの開発手順どおり
python3 src/launch.py
```

日本語フォント修正も入れる場合は `animated-title-font-paths` ブランチの16ファイル（blender/scripts 15本＋windows/views/blender_listview.py）を重ねてください。upstream PRは https://github.com/OpenShot/openshot-qt/pull/6311 です。

PixVerse生成には公式CLIが必要です（1回だけ）:

```bash
npm install -g pixverse
pixverse auth login
```

生成は自分のPixVerseアカウント（Web/CPPクレジット）で実行されます。APIキーは不要です。

## 3. 全部入りパッケージを自分でビルドする

公式リリースバイナリーへ変更ファイルだけを適用して再パッケージする方式です（openshot-qtはPython製で再コンパイル不要）。

- GitHub Actions: `.github/workflows/build-pixverse-edition.yml` を手動実行（Windowsポータブルzip / macOSアプリzip / Linux AppImage）
- ローカル: 公式バイナリーを展開し、`.github/scripts/apply_pixverse_edition.py --root <windows/main_window.pyのあるディレクトリ> --pixverse-src src --font-src <fontブランチ>/src` を実行して再パッケージ
- 詳細: `docs/pixverse-edition-build.md`

## ライセンスと商標

- 本フォークはGPLv3以降。改変・再配布する場合はソース公開とライセンス表示を守ってください。
- 非公式フォークであり、OpenShot StudiosおよびPixVerseとの提携・推奨関係はありません。
- PixVerseのロゴは公式ブランドページ（https://pixverse.ai/en/brand）のファイルを無改変で使用しています。再配布時にロゴの扱いを変える場合はPixVerseのブランドガイドラインを確認してください。
- 不具合報告・改善提案はIssuesへ: https://github.com/daywalkerjp-pixel/openshot-qt/issues
