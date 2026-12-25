# PixVerse Generate add-on for OpenShot (drop-in package)

**Powered by PixVerse.** Adds **Generate > Generate with PixVerse...**
(Ctrl+Shift+G) to an existing OpenShot installation. Generate AI
video with PixVerse models — including Seedance, Kling, Veo and Wan
hosted by PixVerse — through the official PixVerse CLI on your own
account, and the clip lands in Project Files automatically.

## Install

1. Install the official PixVerse CLI once (Node.js 22.12+):

   ```
   npm install -g pixverse
   pixverse auth login
   ```

2. Run the installer for your OS (close OpenShot first):

   - Windows: double-click `install.bat`
     (if OpenShot is in Program Files, right-click > Run as administrator)
   - macOS / Linux: `./install.sh`

   If auto-detection fails, point it at your OpenShot folder:
   `python install.py --path "<folder containing windows/main_window.py>"`

3. Start OpenShot: **Generate > Generate with PixVerse...**

The installer copies two Python modules and applies a small anchored
patch to `windows/main_window.py`, keeping a backup
(`main_window.py.pixverse-backup`). If your OpenShot version does not
match the supported anchors (tested: 4.3.x) it refuses and changes
nothing. Re-running upgrades the modules.

## Uninstall

```
python install.py --uninstall
```

Restores the original `main_window.py` from backup and removes the
two modules.

## Docs

- `docs/pixverse-generate-README.md` — short guide (EN/JA)
- `docs/pixverse-generate-guide.md` — how-to & tips (EN/JA)

## License / trademarks

GPLv3 or later, same as OpenShot. PixVerse is a trademark of its
owner; the dialog logo is the official file from
https://pixverse.ai/en/brand, used unmodified. This add-on is not
affiliated with or endorsed by PixVerse or OpenShot Studios.
Generation spends your PixVerse account credits; label AI-generated
content where the publishing platform requires it.

---

# OpenShot用 PixVerse Generate add-on（ドロップイン配布）

**Powered by PixVerse。** 既存のOpenShotに
**Generate > Generate with PixVerse...**（Ctrl+Shift+G）を追加します。
公式PixVerse CLI経由でご自身のアカウントから生成し、Seedance、
Kling、Veo、WanなどPixVerseがホストするモデルも使えます。
完成クリップはProject Filesへ自動追加されます。

## インストール

1. 公式PixVerse CLIを一度だけ導入（Node.js 22.12以上）:

   ```
   npm install -g pixverse
   pixverse auth login
   ```

2. OpenShotを閉じてインストーラを実行:

   - Windows: `install.bat` をダブルクリック
     （Program Files配下なら右クリック→管理者として実行）
   - macOS / Linux: `./install.sh`

   自動検出できない場合は
   `python install.py --path "<windows/main_window.py のあるフォルダ>"`

3. OpenShotを起動し **Generate > Generate with PixVerse...**

インストーラはPythonモジュール2点をコピーし、
`windows/main_window.py` へアンカー照合付きの小さなパッチを当て、
バックアップ（`main_window.py.pixverse-backup`）を残します。
対応アンカーと一致しないバージョン（検証済みは4.3.x）では何も
変更せず中止します。再実行でモジュールだけ更新できます。

## アンインストール

```
python install.py --uninstall
```

元の `main_window.py` を復元し、モジュール2点を削除します。

## ドキュメント

- `docs/pixverse-generate-README.md` — 短いガイド（日英）
- `docs/pixverse-generate-guide.md` — 使い方とTips（日英）

## ライセンス・商標

OpenShotと同じGPLv3以降。PixVerseは各権利者の商標で、ロゴは
公式ブランドページのファイルを無改変で使用しています。本add-onは
PixVerseおよびOpenShot Studiosと提携・推奨関係にありません。
生成にはPixVerseアカウントのクレジットが使われます。投稿先が
求める場合はAI生成コンテンツの表示を行ってください。
