# tools

YW2（真打）とバスターズのQR生成ツール一式のバックアップです。

## 重要: yw2tool

`yw2tool.pyc` は **ソースを紛失したため、コンパイル済み（Python 3.12）のみ**です。

- `python 3.12` なら `import yw2tool` できます（`.pyc` をそのままモジュールとして読み込み）
- `yw2gui.py` / `yw2_export.py` はこの `.pyc` を import して動きます
- 別バージョンの Python では動きません（3.14 用の .pyc も別途あり）

ソースを復元したら `yw2tool.py` に置き換えてください。

## ファイル

```
yw2tool.pyc                 ROM読み取り・名前/アイテム/フラグ解決（ソース無し）
yw2gui.py                   GUI
yw2_export.py               一括出力
yw2_qr_poc_nyan_bell.py     QRペイロード生成（--compress でLZ10）
yw2_qr_poc*.py              旧PoC
ywb_qr.py                   バスターズ版ペイロード生成（--route normal/tekki）
ywb_export.py               バスターズ一括出力
ywb_import.py / ywb_data.py バスターズ データ取り込み
ywb_gui.py                  バスターズGUI
Busters.md / Busters_functions.md   解析メモ
busters_catalog.json / legends.json / trophies.json  取り込み済みデータ
```

## 使い方（真打）

```
python yw2_export.py --kind both --out out
python yw2_export.py --kind boss --out out
```

`yw2tool.pyc` はカレントディレクトリか `sys.path` 上に置いてください。
