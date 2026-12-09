# 妖怪ウォッチバスターズ 赤猫団 Ver.2.3 の図鑑・フラグ・セーブ形式

更新CIAの実行コード、RomFSの定義、ミッション条件式を静的に確認した。`GetGlobal` などで始まる関数名は、実行イメージ内の CExpression 登録表で名前と実装の対応が取れたもの。図鑑メニューの名前は `DictionaryMenu_300n.xq` の文字列テーブル由来。実機検証は未実施。

## 0. 解析対象

製品コード `CTR-U-BYAJ`、更新タイトルID `0x0004000E0016C700`、TMDバージョン `7.12.0` のコンテンツインデックス0を再抽出した。更新CIA全体、圧縮状態の `.code`、伸長後のコードイメージにはそれぞれ別のハッシュがある。

| 対象 | サイズ（B） | SHA-256 | 照合元 |
| --- | ---: | --- | --- |
| 更新CIA全体 | 218027008 | `dda48eb3bc8e57aa8f19e1d1c548c793863ab6ec565a8d75bf9a47e10fb36e77` | 手元のファイルを計測 |
| ExeFS `.code` 圧縮状態 | 3456332 | `bf1567af19ac67b36eb98842d3d4ac9ecf140d8cbddf6c834aaa68a1d137aea5` | ExeFSヘッダーおよび `Busters.md` §0 と一致 |
| 伸長済みコードイメージ | 5992448 | `08cdf84ece59efdff5ed4cf6324565fc0637a6ade997561707cb79d81918d450` | `Busters.md` §0 と一致 |

ExHeader と、伸長済みイメージでページ境界をそろえたファイル位置を照合すると、初期化済みの `.text`、`.rodata`、`.data` で `VA = ファイルオフセット + 0x00100000` が成立する。同一更新イメージの静的な配置は ExHeader で指定される。Old 3DS／New 3DS におけるロード後の実測値と、ヒープ配置の機種差は未確認。

| 区間 | 伸長後のファイル開始 | ExHeader記載のVA開始 | 実データ長 |
| --- | --- | --- | --- |
| `.text` | `0x00000000` | `0x00100000` | `0x00532B00` |
| `.rodata` | `0x00533000` | `0x00633000` | `0x0005379C` |
| `.data` | `0x00587000` | `0x00687000` | `0x0002F144` |

## 1. 図鑑

| 処理 | 確認した名前 | 入力の意味 | 結果・根拠 |
| --- | --- | --- | --- |
| 遭遇済みの参照 | `GetGlobalCharaMetFlag` | 図鑑番号 | 番号をそのまま添字にして遭遇用ビット列から真偽値を読む。CExpression登録表と参照先を照合 |
| 登録完了の参照 | `GetGlobalCharaCompFlagCRC` | キャラクターのPARAM ID | PARAMレコードから図鑑番号を引き、完了用ビット列から真偽値を読む。レコードなし、図鑑番号0は偽。CExpression登録表とPARAM検索処理を照合 |
| 遭遇・完了の更新 | 不明 | 更新経路で解決した図鑑番号 | 遭遇だけを立てる分岐と、遭遇・完了の両方を立てる分岐を確認。初回更新時は同じ番号の第三のビット列も更新する。更新処理の分岐とストア命令を照合 |
| 図鑑画面 | `DictionaryMenu_IsCapture`、`DictionaryMenu_NewUpdate`、`DictionaryMenu_SetNewFlag` | 不明 | `seq/menu/DictionaryMenu_300n.xq` に名前がある。第三のビット列と各関数の対応は不明 |

遭遇と完了は独立したビット列にあり、どちらも同じ図鑑番号を使う。番号は1始まりの表示番号をそのまま使うため、添字を求めるときに1を引かない。各列は32ビット単位で、ワード添字は `番号 >> 5`、ワード内のビット番号は `番号 & 31`。各ワードはリトルエンディアンで、その列内のバイト位置に換算すると `番号 >> 3`、バイト内のビット番号は `番号 & 7`（LSB first）。更新コードの範囲判定は512ビット単位。`chara_param_3.00h.cfg.bin` 上で図鑑採用の非ゼロ番号は1〜470。

| 分類 | 図鑑番号 | 件数 | 根拠 |
| --- | --- | ---: | --- |
| 通常妖怪 | 1〜413、444〜458 | 428 | `Busters.md` §3、採用PARAMとボス分類の照合 |
| ボス | 414〜443 | 30 | 同上 |
| 月兎組追加ボス | 459〜470 | 12 | 同上、本体版の採用番号との差分 |

ボスの代表PARAMも同じ番号表に入り、完了参照の経路にボス番号や月兎組追加番号を除外する判定は見つからなかった。したがって静的にはボスの登録状態も同じ完了ビット列から参照される。ボスを倒したときの各更新経路、通常妖怪の加入時との違い、月兎組12枠それぞれの実機での登録契機は未確認。

## 2. フラグの型と保存形式

`data/res/sys/flag_config_0.01.cfg.bin` には1,599行、1,572種類のhashがある。`FLAG_INFO_BEGIN` がグループ、`FLAG_INFO` が添字とhashを定義する。`FLAG_INFO` の16バイト間隔はCFGの行サイズ。実行時は参照関数の種類が検索グループを選び、そのグループ内でhashを添字に引き直す。同じhashが複数のグループに存在する。

| グループ | 行数 | 定義添字範囲 | 名前 | 確認した処理 |
| ---: | ---: | --- | --- | --- |
| 0 | 1391 | 0〜2343 | `GetGlobalBitFlag`、`SetGlobalBitFlag` | 全体状態のビット列。読み取りは真偽値。更新は既存ワードを読み、該当ビットだけを変更 |
| 1 | 1 | 0 | 不明 | CFGに1行。値の表現と利用箇所は不明 |
| 6 | 86 | 0〜138 | `GetGlobalByteFlag`、`SetGlobalByteFlag` | 全体状態のバイト配列。1添字につき符号なし1バイト |
| 7 | 94 | 0〜145 | `GetTempBitFlag` | 一時フラグ用の別のビット列。読み取りは真偽値 |
| 8 | 27 | 0〜110 | `GetTempByteFlag` | 一時フラグ用の別のバイト配列。1添字につき符号なし1バイト |

ビット型は `i >> 5` のワード内の `i & 31` ビットを参照する。バイト型は先頭から `i` バイト目を参照する。添字範囲には欠番がある。`GetGlobalMissionClearFlagCRC` はミッションIDをミッション定義で引き、専用のクリア状態を読む。グループ0のhash参照や図鑑の完了判定とは独立している。

日本版赤猫団の月兎組は拡張データの `000016c6:/yw-b_ca/` に `head.yw` とスロット別の `game*.yw` がある。既存のセーブ解析実装 `ywb_getto_proc` は `head.yw` 由来のデータで本体の復号に必要な鍵を生成し、`yw2_proc` と `yw_proc` で認証・CRC32の検査を行う。復号後の `game*.yw` は型と長さを持つセクション構造で、`gamefix.busters.validate` は一部セクションの並びを内容から再計算する。図鑑・フラグのセクション型と復号後の位置、グループ7・8の永続化、メニュー再表示やオートセーブのタイミングは未確認。実機セーブのバイト変更は整合性を崩す可能性がある。[拡張データのファイル構成](https://github.com/YureiResearchInstitute/yw_save/blob/master/README.md#getto-gumi)・[復号実装](https://github.com/YureiResearchInstitute/yw_save/blob/master/yw_save.py)・[セクションの検査実装](https://github.com/YureiResearchInstitute/yw_save/blob/master/gamefix/busters.py)

## 3. ボス戦の条件

`data/res/mission/mission_0.01m.cfg.bin` の `MISSION_CONFIG_INFO` 第17・第18フィールドをBase64展開し、CExpressionの演算子と更新版の関数名CRCを照合した。列番号は1始まり。下表は各列に格納された条件式であり、どの画面でどちらの列を評価するかは未確認。`0x0DA185DB` は複数の進行しきい値で参照されるバイト型で、初回会話や日次の状態を示す根拠は得られていない。[CExpressionの形式仕様](https://github.com/n123git/yw-cond/blob/main/docs/format-docs.md)

| 条件で参照するhash | グループ | 添字 | 意味が確認できた範囲 | `FLAG_INFO` のCFG行位置 |
| --- | ---: | ---: | --- | --- |
| `0x0DA185DB` | 6 | 81 | 月兎組の進行値。ミッションによって1、5、6、10、11などと比較される | `0x00005A38` |
| `0xB95C81F1` | 0 | 60 | 赤魔寝鬼・白古魔のソロ戦などで真が要求される。書き込み契機は不明 | `0x000001B0` |
| `0xC6DBFE07` | 0 | 99 | ピンクエンペラーのチャレンジ行で真が要求される | `0x000003D0` |
| `0x0C547678` | 0 | 1846 | VIPパトロール行の第18フィールドで `!= 1`。日次リセット処理は未確認 | `0x00003A90` |

以下の条件式では `進行値` を `GetGlobalByteFlag(0x0DA185DB)`、`月兎組` を `IsGettoFlag() == 1`、`版` を `GetGameVersion()`、`クリア(ID)` を `GetGlobalMissionClearFlagCRC(ID) == 1` と表記する。第17フィールドの赤側の行は版0、白側は版1を条件にする。

| ミッション | ID | 第17フィールド | 第18フィールド | ミッションCFG行位置 |
| --- | --- | --- | --- | --- |
| 160100 めざせ月兎組！紅白ボス合戦！ | `0xFDB88B42` | `進行値 >= 1 && 月兎組` | 空 | `0x000032B8` |
| 170300 第３次スーパーロボニャン大戦 | `0xC35C769C` | `進行値 >= 5 && クリア(0xC0D8A2F2) && 月兎組` | `進行値 >= 6 && クリア(0x4AD741D7)` | `0x00003920` |
| 180200 輝ける赤き守護獣（赤魔寝鬼ゴールド） | `0x40CE8B7A` | `進行値 >= 10 && 月兎組 && 版 == 0` | `クリア(0xF7243037)` | `0x00003BB0` |
| 180300 煌めける白き守護獣（白古魔ゴールド） | `0x410CE14D` | `進行値 >= 10 && 月兎組 && 版 == 1` | `クリア(0xF5628E6E)` | `0x00003C54` |
| 180400 創造神、覚醒（覚醒日ノ神） | `0x4443F7C8` | `進行値 >= 10 && 月兎組 && (版 == 0 または 版 == 1)` | `クリア(0xF6E65A00)` | `0x00003CF8` |
| 180500 伝説の王（ブシ王） | `0x45819DFF` | `クリア(0x4443F7C8) && 月兎組` | `進行値 >= 11` | `0x00003D9C` |
| 820500 月下降臨！ピンクエンペラー！ | `0x283ED496` | `GetGlobalBitFlag(0xC6DBFE07) == 1` | 空 | `0x000090E4` |

`0xF7243037` は「獅子奮迅！白の魔将！！」、`0xF5628E6E` は「千客万来！赤の魔将！！」。ボスとミッションの対応は `BOSS_MISSION_CONFIG_INFO` にあり、赤魔寝鬼ゴールドは同CFGの `0x0000A128`、白古魔ゴールドは `0x0000A150`。公式ガイドでは月兎組ストーリーの開始に「孤高のバスターズダニ！」のクリアと、第7話以降のUSAピョンとの会話が必要。会話済みを示すフィールドは未特定。ピンクエンペラーの通常解放は公式メダルから得る「皇帝の指令書」と真チャレンジミッションに関連する。個別の追加ボスで「当日対戦済み」にあたる状態は未確認。[レベルファイブのストーリー開始条件](https://www.youkai-watch.jp/busters/guide/guide05.html)・[ピンクエンペラーの公式案内](https://www.youkai-watch.jp/busters/topics/qr_pe.html)

## 4. アイテムの数量

アイテム追加処理はアイテム定義の種別を引いてから分岐する。スタック型では既存数量に増分を足し、アイテム定義から読み出した上限と符号なしで比較して、上限を超える場合は上限に置き換える。追加ルーチンの名称は不明。数量を参照する `GetItemNum` の名前はCExpression登録表にある。

| 種別 | CFGの定義上限 | 追加コードで確認した処理 | 根拠 |
| --- | ---: | --- | --- |
| 戦闘用道具・食べ物 | 99 | 同じ種類のスタックの数量を加算し、定義上限で丸める | `ITEM_BATTLE`、数量の加算・比較・ストア分岐 |
| 消費品・素材 | 99 | 同上。戦闘用道具とは別の所持区分 | `ITEM_CONSUME`／`ITEM_ELEMENT`、数量の加算・比較・ストア分岐 |
| 装備 | 99 | 数量加算と定義上限での丸めは戦闘用道具と同じ分岐 | `ITEM_EQUIPMENT`、種別コード50と10の分岐先を照合 |
| 重要品 | 1 | 既存レコードを検索し、あればそれを使う。なければ1枠を確保する | `ITEM_IMPORTANT`、既存レコード検索分岐 |
| オーラ | 1 | 空き枠に1レコードを作る独立した分岐 | `ITEM_AURA`、種別コード80の分岐先を照合 |
| 魂 | 1 | 空き枠に1レコードを作る分岐。数量をスタックに足す処理はない | `ITEM_SOUL`、空き枠の確保・初期値設定分岐 |

スタック型では99を加えると上限99のスタックは99になる。100以上でも加算結果が上限を超えれば上限になる。増分0は、既存スタックでは数量を保つ。新規追加経路は増分0でも空き枠を探すため、所持欄と保存に0個がどう表れるかは未確認。負の増分で加算結果が0以上ならその値が比較される。結果が負なら、符号なし比較で上限より大きい扱いになり上限側に分岐する。これは内部ルーチンの命令から確認した挙動で、通常プレイで負数が渡るかは未確認。

## 5. 未確認事項

| 項目 | 状態 |
| --- | --- |
| 図鑑更新ルーチンの元の関数名、各ボスの遭遇・討伐時の実機挙動 | 不明／実機未確認 |
| ボス解放で各条件フィールドを評価する画面、初回会話・日次状態の書き込み契機 | 不明／実機未確認 |
| 図鑑・フラグを含む復号済みセーブセクションの正確な番号と位置 | 不明。比較に使える月兎組のセーブは手元の対象資料から見つからなかった |
| Old 3DSとNew 3DSでのロード後の配置、保存とメニュー再表示 | 実機未確認 |

## 6. 名前付きイベントフラグ

更新版の `flag_config_0.01.cfg.bin` と、本体・更新の `XQ32` 文字列テーブルをCRC32で再照合した。名前が分かる定義は全グループで **213件、212種類の名前**。グループ0は **202件（本体にもあるhash 176件、更新追加26件）**。残り11件はグループ6に2件、グループ7に6件、グループ8に3件ある。名前とhashの対応は、スクリプト内の完全一致文字列から再計算した値で確認した。

| グループ0の分類 | 件数 | 更新追加 | 用途・根拠 |
| --- | ---: | ---: | --- |
| `ev01_*`〜`ev17_*` | 138 | 19 | 章別・共通トリガーのイベント進行。`RunEvent` がイベントを開始し、`WaitEvent` が待機処理の後に同じ名前のフラグを立てる例を確認 |
| `hlp_*` | 50 | 7 | チュートリアル・ヘルプの表示と登録。`hlp_010` は第1話イベント `ev01_0280` から `HelpTalkRun` に渡る。`HelpTalkRunEx` はヘルプを開く処理の冒頭で該当フラグを立てる経路を持つ |
| `notebook_bonus_coop_*` | 6 | 0 | きょうりょくプレイの手帳ボーナス。`NoteBookMenu_Bonus` と `NoteBookMenu_CheckBonus` が参照 |
| `notebook_bonus_pass_*` | 6 | 0 | すれちがい通信の手帳ボーナス。同じ確認処理が参照 |
| `get_y133800` | 1 | 0 | ふぶきちゃんの入手・登録に関係。`YokaiCircleMenu_InfoUpdateEx` と `YokaiCircleMenu_CreateCircle` がPARAM `0x9A4949D5` の分岐でこのフラグを読む |
| `souvenir_10` | 1 | 0 | おみやげ関連。`YokaiCircleMenu_DecideRun` の処理に現れる。具体的な受取物とグループ0側の更新契機は未確認 |
| **合計** | **202** | **26** |  |

手帳ボーナスは両系列とも、添字末尾 `01`〜`06` の順に 30・50・100・300・500・1000 のしきい値を使う。`NoteBookMenu_CheckBonus` は、しきい値以上かつ該当フラグが未設定のときに報酬処理を通し、そのフラグを立てる。`hlp_*` は表示・登録に連動するため、既読の扱いは画面の動作も含めて確認が必要。

イベント名は起動名と進行フラグに共用される例がある。`ev01_0100` と `ev01_0280` は `seq/phs/c01_trigger_0.01.xq` の `RunCmd_Phase1` から呼ばれる。先にフラグが立っていると進行判定に影響する可能性がある。個別イベントのスキップ可否、演出だけが省略されるか、前後の処理まで変わるかは未確認。[XQ32の形式仕様](https://github.com/onepiecefreak3/XtractQuery/blob/master/docs/FormatSpecification.md)・[XQ32の命令仕様](https://github.com/onepiecefreak3/XtractQuery/blob/master/docs/ScriptSpecification.md)

### ストーリーイベントの接頭辞別件数

| 接頭辞 | 件数 | 更新追加 | 主な名称照合元 |
| --- | ---: | ---: | --- |
| `ev01_*` | 22 | 2 | `seq/phs/c01_trigger_0.01.xq` |
| `ev02_*` | 15 | 0 | `seq/phs/c02_trigger_0.01.xq` |
| `ev03_*` | 8 | 0 | `seq/phs/c03_trigger_0.01.xq` |
| `ev04_*` | 7 | 0 | `seq/phs/c04_trigger_0.01.xq` |
| `ev05_*` | 6 | 0 | `seq/phs/c05_trigger_0.01.xq` |
| `ev06_*` | 6 | 0 | `seq/phs/c06_trigger_0.01.xq` |
| `ev07_*` | 6 | 0 | `seq/phs/c07_trigger_0.01.xq` |
| `ev08_*` | 7 | 0 | `seq/phs/c08_trigger_0.01.xq` |
| `ev09_*` | 6 | 0 | `seq/phs/c09_trigger_0.01.xq` |
| `ev10_*` | 5 | 0 | `seq/phs/c10_trigger_0.01.xq` |
| `ev11_*` | 7 | 0 | `seq/phs/c11_trigger_0.01.xq`、`seq/sys/common_trigger_0.01.xq` |
| `ev13_*` | 24 | 2 | `seq/sys/common_trigger_0.01.xq` |
| `ev15_*` | 6 | 2 | `seq/prog_common_007b.xq`、`seq/sys/common_trigger_0.01.xq` |
| `ev16_*` | 5 | 5 | `seq/sys/common_trigger_0.01.xq` |
| `ev17_*` | 8 | 8 | `seq/sys/common_trigger_0.01.xq` |

グループ0の名前照合では `ev12_*` と `ev14_*` は見つからなかった。集計は名前を特定できた定義に限る。

### 名前付きフラグ全213件

出典は `Busters.md` §4 の更新版フラグ全定義。グループ・添字順。名称照合元は文字列が見つかったスクリプト。CFG行位置は `flag_config_0.01.cfg.bin` のファイル先頭を基準とする。

同じ `souvenir_10`（`0xC5A0EABE`）がグループ0の添字130とグループ7の添字120にある。グループ7の `decide_event_skip`（`0x6A187D8C`、添字8）はメンバー追加メニューで名前を確認した一時フラグ。用途の詳細は未確認。

```tsv
名前	hash	グループ	添字	分類	本体との比較	CFG行位置	名称照合元
souvenir_10	0xC5A0EABE	0	130	おみやげ	既存	0x000005C0	seq/menu/YokaiCircleMenu.xq
ev13_1110	0x21C1ECD0	0	181	ストーリーイベント	既存	0x00000790	seq/sys/common_trigger_0.01.xq
ev13_1120	0x0AECBF13	0	182	ストーリーイベント	既存	0x000007A0	seq/sys/common_trigger_0.01.xq
ev13_1130	0x13F78E52	0	183	ストーリーイベント	既存	0x000007B0	seq/sys/common_trigger_0.01.xq
ev13_1140	0x5CB61895	0	184	ストーリーイベント	既存	0x000007C0	seq/sys/common_trigger_0.01.xq
ev13_1150	0x45AD29D4	0	185	ストーリーイベント	既存	0x000007D0	seq/sys/common_trigger_0.01.xq
ev13_1160	0x6E807A17	0	186	ストーリーイベント	既存	0x000007E0	seq/sys/common_trigger_0.01.xq
ev13_1170	0x779B4B56	0	187	ストーリーイベント	既存	0x000007F0	seq/sys/common_trigger_0.01.xq
ev13_1180	0xF0035799	0	188	ストーリーイベント	既存	0x00000800	seq/sys/common_trigger_0.01.xq
ev13_1190	0xE91866D8	0	189	ストーリーイベント	既存	0x00000810	seq/sys/common_trigger_0.01.xq
ev13_1200	0x3A9C63C8	0	190	ストーリーイベント	既存	0x00000820	seq/sys/common_trigger_0.01.xq
ev13_1210	0x23875289	0	191	ストーリーイベント	既存	0x00000830	seq/sys/common_trigger_0.01.xq
get_y133800	0x65C1E84E	0	192	妖怪入手・登録	既存	0x00000840	seq/menu/YokaiCircleMenu.xq
ev13_1420	0x0C277DF8	0	193	ストーリーイベント	追加	0x00000850	seq/sys/common_trigger_0.01.xq
ev13_1810	0x2E10D75F	0	194	ストーリーイベント	追加	0x00000860	seq/sys/common_trigger_0.01.xq
ev01_0100	0x6BD9104B	0	201	ストーリーイベント	既存	0x000008A0	seq/phs/c01_trigger_0.01.xq
ev01_0200	0x699FAE12	0	202	ストーリーイベント	既存	0x000008B0	seq/phs/c01_trigger_0.01.xq
ev01_0230	0x42B2FDD1	0	203	ストーリーイベント	既存	0x000008C0	seq/phs/c01_trigger_0.01.xq
ev01_0250	0x14E85A57	0	204	ストーリーイベント	既存	0x000008D0	seq/phs/c01_trigger_0.01.xq
ev01_0280	0xA146241A	0	205	ストーリーイベント	既存	0x000008E0	seq/phs/c01_trigger_0.01.xq
ev01_0300	0x685DC425	0	206	ストーリーイベント	既存	0x000008F0	seq/phs/c01_trigger_0.01.xq
ev01_0350	0x152A3060	0	207	ストーリーイベント	既存	0x00000900	seq/phs/c01_trigger_0.01.xq
ev01_0400	0x6D12D2A0	0	208	ストーリーイベント	既存	0x00000910	seq/phs/c01_trigger_0.01.xq
ev01_0450	0x106526E5	0	209	ストーリーイベント	既存	0x00000920	seq/phs/c01_trigger_0.01.xq
ev01_0500	0x6CD0B897	0	210	ストーリーイベント	既存	0x00000930	seq/phs/c01_trigger_0.01.xq
ev01_0550	0x11A74CD2	0	211	ストーリーイベント	既存	0x00000940	seq/phs/c01_trigger_0.01.xq
ev01_0600	0x6E9606CE	0	212	ストーリーイベント	既存	0x00000950	seq/phs/c01_trigger_0.01.xq
ev01_0650	0x13E1F28B	0	213	ストーリーイベント	既存	0x00000960	seq/phs/c01_trigger_0.01.xq
ev01_0700	0x6F546CF9	0	214	ストーリーイベント	既存	0x00000970	seq/phs/c01_trigger_0.01.xq
ev01_0750	0x122398BC	0	215	ストーリーイベント	既存	0x00000980	seq/phs/c01_trigger_0.01.xq
ev01_0800	0x64082BC4	0	216	ストーリーイベント	既存	0x00000990	seq/phs/c01_trigger_0.01.xq
ev01_0850	0x197FDF81	0	217	ストーリーイベント	既存	0x000009A0	seq/phs/c01_trigger_0.01.xq
ev01_0900	0x65CA41F3	0	218	ストーリーイベント	既存	0x000009B0	seq/phs/c01_trigger_0.01.xq
ev01_0950	0x18BDB5B6	0	219	ストーリーイベント	既存	0x000009C0	seq/phs/c01_trigger_0.01.xq
ev02_0100	0xED4D62E5	0	226	ストーリーイベント	既存	0x00000A20	seq/phs/c02_trigger_0.01.xq
ev02_0200	0xEF0BDCBC	0	227	ストーリーイベント	既存	0x00000A30	seq/phs/c02_trigger_0.01.xq
ev02_0250	0x927C28F9	0	228	ストーリーイベント	既存	0x00000A40	seq/phs/c02_trigger_0.01.xq
ev02_0300	0xEEC9B68B	0	229	ストーリーイベント	既存	0x00000A50	seq/phs/c02_trigger_0.01.xq
ev02_0400	0xEB86A00E	0	230	ストーリーイベント	既存	0x00000A60	seq/phs/c02_trigger_0.01.xq
ev02_0500	0xEA44CA39	0	231	ストーリーイベント	既存	0x00000A70	seq/phs/c02_trigger_0.01.xq
ev02_0600	0xE8027460	0	232	ストーリーイベント	既存	0x00000A80	seq/phs/c02_trigger_0.01.xq
ev02_0700	0xE9C01E57	0	233	ストーリーイベント	既存	0x00000A90	seq/phs/c02_trigger_0.01.xq
ev02_0800	0xE29C596A	0	234	ストーリーイベント	既存	0x00000AA0	seq/phs/c02_trigger_0.01.xq
ev02_0230	0xC4268F7F	0	236	ストーリーイベント	既存	0x00000AC0	seq/phs/c02_trigger_0.01.xq
ev02_0220	0xDD3DBE3E	0	237	ストーリーイベント	既存	0x00000AD0	seq/phs/c02_trigger_0.01.xq
ev02_0240	0x8B6719B8	0	238	ストーリーイベント	既存	0x00000AE0	seq/phs/c02_trigger_0.01.xq
ev02_0260	0xB9517B3A	0	239	ストーリーイベント	既存	0x00000AF0	seq/phs/c02_trigger_0.01.xq
ev02_0270	0xA04A4A7B	0	240	ストーリーイベント	既存	0x00000B00	seq/phs/c02_trigger_0.01.xq
ev03_0100	0x2611B140	0	241	ストーリーイベント	既存	0x00000B10	seq/phs/c03_trigger_0.01.xq
ev03_0200	0x24570F19	0	242	ストーリーイベント	既存	0x00000B20	seq/phs/c03_trigger_0.01.xq
ev03_0300	0x2595652E	0	243	ストーリーイベント	既存	0x00000B30	seq/phs/c03_trigger_0.01.xq
ev03_0400	0x20DA73AB	0	244	ストーリーイベント	既存	0x00000B40	seq/phs/c03_trigger_0.01.xq
ev03_0500	0x2118199C	0	245	ストーリーイベント	既存	0x00000B50	seq/phs/c03_trigger_0.01.xq
ev03_0600	0x235EA7C5	0	246	ストーリーイベント	既存	0x00000B60	seq/phs/c03_trigger_0.01.xq
ev03_0700	0x229CCDF2	0	247	ストーリーイベント	既存	0x00000B70	seq/phs/c03_trigger_0.01.xq
ev04_0100	0x3B1481F8	0	254	ストーリーイベント	既存	0x00000B90	seq/phs/c04_trigger_0.01.xq
ev04_0200	0x39523FA1	0	255	ストーリーイベント	既存	0x00000BA0	seq/phs/c04_trigger_0.01.xq
ev04_0300	0x38905596	0	256	ストーリーイベント	既存	0x00000BB0	seq/phs/c04_trigger_0.01.xq
ev04_0400	0x3DDF4313	0	257	ストーリーイベント	既存	0x00000BC0	seq/phs/c04_trigger_0.01.xq
ev04_0500	0x3C1D2924	0	258	ストーリーイベント	既存	0x00000BD0	seq/phs/c04_trigger_0.01.xq
ev04_0600	0x3E5B977D	0	259	ストーリーイベント	既存	0x00000BE0	seq/phs/c04_trigger_0.01.xq
ev05_0100	0xF048525D	0	266	ストーリーイベント	既存	0x00000C10	seq/phs/c05_trigger_0.01.xq
ev05_0200	0xF20EEC04	0	267	ストーリーイベント	既存	0x00000C20	seq/phs/c05_trigger_0.01.xq
ev05_0300	0xF3CC8633	0	268	ストーリーイベント	既存	0x00000C30	seq/phs/c05_trigger_0.01.xq
ev05_0400	0xF68390B6	0	269	ストーリーイベント	既存	0x00000C40	seq/phs/c05_trigger_0.01.xq
ev05_0500	0xF741FA81	0	270	ストーリーイベント	既存	0x00000C50	seq/phs/c05_trigger_0.01.xq
ev06_0100	0x76DC20F3	0	277	ストーリーイベント	既存	0x00000C70	seq/phs/c06_trigger_0.01.xq
ev06_0200	0x749A9EAA	0	278	ストーリーイベント	既存	0x00000C80	seq/phs/c06_trigger_0.01.xq
ev06_0300	0x7558F49D	0	279	ストーリーイベント	既存	0x00000C90	seq/phs/c06_trigger_0.01.xq
ev06_0400	0x7017E218	0	280	ストーリーイベント	既存	0x00000CA0	seq/phs/c06_trigger_0.01.xq
ev06_0500	0x71D5882F	0	281	ストーリーイベント	既存	0x00000CB0	seq/phs/c06_trigger_0.01.xq
ev07_0100	0xBD80F356	0	288	ストーリーイベント	既存	0x00000CD0	seq/phs/c07_trigger_0.01.xq
ev07_0200	0xBFC64D0F	0	289	ストーリーイベント	既存	0x00000CE0	seq/phs/c07_trigger_0.01.xq
ev07_0300	0xBE042738	0	290	ストーリーイベント	既存	0x00000CF0	seq/phs/c07_trigger_0.01.xq
ev07_0400	0xBB4B31BD	0	291	ストーリーイベント	既存	0x00000D00	seq/phs/c07_trigger_0.01.xq
ev07_0500	0xBA895B8A	0	292	ストーリーイベント	既存	0x00000D10	seq/phs/c07_trigger_0.01.xq
ev08_0100	0x4CD64183	0	299	ストーリーイベント	既存	0x00000D30	seq/phs/c08_trigger_0.01.xq
ev08_0200	0x4E90FFDA	0	300	ストーリーイベント	既存	0x00000D40	seq/phs/c08_trigger_0.01.xq
ev08_0300	0x4F5295ED	0	301	ストーリーイベント	既存	0x00000D50	seq/phs/c08_trigger_0.01.xq
ev08_0400	0x4A1D8368	0	302	ストーリーイベント	既存	0x00000D60	seq/phs/c08_trigger_0.01.xq
ev08_0500	0x4BDFE95F	0	303	ストーリーイベント	既存	0x00000D70	seq/phs/c08_trigger_0.01.xq
ev08_0600	0x49995706	0	304	ストーリーイベント	既存	0x00000D80	seq/phs/c08_trigger_0.01.xq
ev09_0100	0x878A9226	0	311	ストーリーイベント	既存	0x00000DA0	seq/phs/c09_trigger_0.01.xq
ev09_0200	0x85CC2C7F	0	312	ストーリーイベント	既存	0x00000DB0	seq/phs/c09_trigger_0.01.xq
ev09_0300	0x840E4648	0	313	ストーリーイベント	既存	0x00000DC0	seq/phs/c09_trigger_0.01.xq
ev09_0400	0x814150CD	0	314	ストーリーイベント	既存	0x00000DD0	seq/phs/c09_trigger_0.01.xq
ev09_0500	0x80833AFA	0	315	ストーリーイベント	既存	0x00000DE0	seq/phs/c09_trigger_0.01.xq
ev10_0100	0x06F2C85A	0	322	ストーリーイベント	既存	0x00000E00	seq/phs/c10_trigger_0.01.xq
ev10_0200	0x04B47603	0	323	ストーリーイベント	既存	0x00000E10	seq/phs/c10_trigger_0.01.xq
ev10_0300	0x05761C34	0	324	ストーリーイベント	既存	0x00000E20	seq/phs/c10_trigger_0.01.xq
ev10_0400	0x00390AB1	0	325	ストーリーイベント	既存	0x00000E30	seq/phs/c10_trigger_0.01.xq
ev11_0100	0xCDAE1BFF	0	332	ストーリーイベント	既存	0x00000E50	seq/phs/c11_trigger_0.01.xq
ev11_0200	0xCFE8A5A6	0	333	ストーリーイベント	既存	0x00000E60	seq/phs/c11_trigger_0.01.xq
ev11_0300	0xCE2ACF91	0	334	ストーリーイベント	既存	0x00000E70	seq/phs/c11_trigger_0.01.xq
ev11_0400	0xCB65D914	0	335	ストーリーイベント	既存	0x00000E80	seq/phs/c11_trigger_0.01.xq
ev11_0500	0xCAA7B323	0	336	ストーリーイベント	既存	0x00000E90	seq/phs/c11_trigger_0.01.xq
ev11_0600	0xC8E10D7A	0	337	ストーリーイベント	既存	0x00000EA0	seq/phs/c11_trigger_0.01.xq
ev11_0700	0xC923674D	0	338	ストーリーイベント	既存	0x00000EB0	seq/sys/common_trigger_0.01.xq
ev01_0990	0xB408FABA	0	344	ストーリーイベント	既存	0x00000EE0	seq/phs/c01_trigger_0.01.xq
ev02_0990	0x329C8814	0	345	ストーリーイベント	既存	0x00000EF0	seq/phs/c02_trigger_0.01.xq
ev03_0990	0xF9C05BB1	0	346	ストーリーイベント	既存	0x00000F00	seq/phs/c03_trigger_0.01.xq
ev04_0990	0xE4C56B09	0	347	ストーリーイベント	既存	0x00000F10	seq/phs/c04_trigger_0.01.xq
ev05_0990	0x2F99B8AC	0	348	ストーリーイベント	既存	0x00000F20	seq/phs/c05_trigger_0.01.xq
ev06_0990	0xA90DCA02	0	349	ストーリーイベント	既存	0x00000F30	seq/phs/c06_trigger_0.01.xq
ev07_0990	0x625119A7	0	350	ストーリーイベント	既存	0x00000F40	seq/phs/c07_trigger_0.01.xq
ev08_0990	0x9307AB72	0	351	ストーリーイベント	既存	0x00000F50	seq/phs/c08_trigger_0.01.xq
ev09_0990	0x585B78D7	0	352	ストーリーイベント	既存	0x00000F60	seq/phs/c09_trigger_0.01.xq
ev10_0990	0xD92322AB	0	353	ストーリーイベント	既存	0x00000F70	seq/phs/c10_trigger_0.01.xq
ev13_2020	0x199B7ACA	0	355	ストーリーイベント	既存	0x00000F80	seq/sys/common_trigger_0.01.xq
ev13_2030	0x00804B8B	0	356	ストーリーイベント	既存	0x00000F90	seq/sys/common_trigger_0.01.xq
ev13_2040	0x4FC1DD4C	0	357	ストーリーイベント	既存	0x00000FA0	seq/sys/common_trigger_0.01.xq
ev13_2050	0x56DAEC0D	0	358	ストーリーイベント	既存	0x00000FB0	seq/sys/common_trigger_0.01.xq
ev13_2060	0x7DF7BFCE	0	359	ストーリーイベント	既存	0x00000FC0	seq/sys/common_trigger_0.01.xq
ev13_2070	0x64EC8E8F	0	360	ストーリーイベント	既存	0x00000FD0	seq/sys/common_trigger_0.01.xq
ev15_2400	0xFAFD5389	0	367	ストーリーイベント	既存	0x00001020	seq/sys/common_trigger_0.01.xq
ev15_3100	0x448AF607	0	376	ストーリーイベント	既存	0x00001040	seq/sys/common_trigger_0.01.xq
ev15_3200	0x46CC485E	0	377	ストーリーイベント	既存	0x00001050	seq/sys/common_trigger_0.01.xq
ev15_0450	0x2D836F47	0	389	ストーリーイベント	既存	0x00001070	seq/prog_common_007b.xq
ev13_5300	0xB43C9EA8	0	392	ストーリーイベント	既存	0x00001090	seq/sys/common_trigger_0.01.xq
ev13_6300	0xA6893146	0	394	ストーリーイベント	既存	0x000010B0	seq/sys/common_trigger_0.01.xq
ev13_7300	0x1E355623	0	396	ストーリーイベント	既存	0x000010D0	seq/sys/common_trigger_0.01.xq
ev13_8500	0x42DB3AC7	0	398	ストーリーイベント	既存	0x000010F0	seq/sys/common_trigger_0.01.xq
ev13_9300	0xFEEA2110	0	400	ストーリーイベント	既存	0x00001110	seq/sys/common_trigger_0.01.xq
hlp_320	0xDD3BD2F2	0	403	ヘルプ・チュートリアル	追加	0x00001130	seq/event/ev15_3300.xq
hlp_010	0xF4503F68	0	405	ヘルプ・チュートリアル	既存	0x00001150	seq/event/ev01_0280.xq
hlp_020	0xDF7D6CAB	0	407	ヘルプ・チュートリアル	既存	0x00001170	seq/event/ev01_0300.xq
hlp_030	0xC6665DEA	0	409	ヘルプ・チュートリアル	既存	0x00001190	seq/event/ev01_0400.xq
hlp_040	0x8927CB2D	0	411	ヘルプ・チュートリアル	既存	0x000011B0	seq/event/ev01_0500.xq
hlp_050	0x903CFA6C	0	413	ヘルプ・チュートリアル	既存	0x000011D0	seq/event/ev01_0600.xq
hlp_060	0xBB11A9AF	0	415	ヘルプ・チュートリアル	既存	0x000011F0	seq/event/ev01_0700.xq
hlp_070	0xA20A98EE	0	417	ヘルプ・チュートリアル	既存	0x00001210	seq/event/ev01_0700.xq
hlp_080	0x25928421	0	419	ヘルプ・チュートリアル	既存	0x00001230	seq/event/ev01_0850.xq
hlp_090	0x3C89B560	0	421	ヘルプ・チュートリアル	既存	0x00001250	seq/common_trigger_0.01.xq
hlp_100	0xEC89641E	0	423	ヘルプ・チュートリアル	既存	0x00001270	seq/event/ev02_0270.xq
hlp_110	0xF592555F	0	425	ヘルプ・チュートリアル	既存	0x00001290	seq/event/ev02_0400.xq
hlp_140	0x88E5A11A	0	431	ヘルプ・チュートリアル	既存	0x000012F0	seq/common_trigger_0.01.xq
hlp_150	0x91FE905B	0	433	ヘルプ・チュートリアル	既存	0x00001310	seq/event/ev03_0100.xq
hlp_160	0xBAD3C398	0	435	ヘルプ・チュートリアル	既存	0x00001330	seq/event/ev03_0200.xq
hlp_170	0xA3C8F2D9	0	437	ヘルプ・チュートリアル	既存	0x00001350	seq/event/ev03_0300.xq
hlp_180	0x2450EE16	0	439	ヘルプ・チュートリアル	既存	0x00001370	seq/event/ev04_0200.xq
hlp_190	0x3D4BDF57	0	441	ヘルプ・チュートリアル	既存	0x00001390	seq/event/ev06_0200.xq
hlp_200	0xEECFDA47	0	443	ヘルプ・チュートリアル	既存	0x000013B0	seq/event/ev11_0200.xq
hlp_210	0xF7D4EB06	0	445	ヘルプ・チュートリアル	既存	0x000013D0	seq/event/ev15_6000.xq
hlp_220	0xDCF9B8C5	0	447	ヘルプ・チュートリアル	既存	0x000013F0	seq/event/ev15_2900.xq
hlp_230	0xC5E28984	0	449	ヘルプ・チュートリアル	既存	0x00001410	seq/event/ev15_4000.xq
hlp_240	0x8AA31F43	0	451	ヘルプ・チュートリアル	既存	0x00001430	seq/event/ev02_0250.xq
hlp_250	0x93B82E02	0	453	ヘルプ・チュートリアル	既存	0x00001450	seq/event/ev11_0100.xq
hlp_410	0xF35997B4	0	457	ヘルプ・チュートリアル	既存	0x00001490	seq/event/ev01_0300.xq
hlp_440	0x8E2E63F1	0	463	ヘルプ・チュートリアル	既存	0x000014F0	seq/event/ev01_0650.xq
hlp_460	0xBC180173	0	467	ヘルプ・チュートリアル	既存	0x00001530	seq/event/ev01_0650.xq
hlp_600	0xE9C6729B	0	469	ヘルプ・チュートリアル	既存	0x00001550	seq/event/ev01_0350.xq
hlp_620	0xDBF01019	0	473	ヘルプ・チュートリアル	既存	0x00001590	seq/event/ev01_0350.xq
hlp_630	0xC2EB2158	0	475	ヘルプ・チュートリアル	既存	0x000015B0	seq/event/ev01_0800.xq
hlp_640	0x8DAAB79F	0	477	ヘルプ・チュートリアル	既存	0x000015D0	seq/event/ev02_0250.xq
hlp_650	0x94B186DE	0	479	ヘルプ・チュートリアル	既存	0x000015F0	seq/event/ev02_0700.xq
hlp_800	0xE3585F91	0	481	ヘルプ・チュートリアル	既存	0x00001610	seq/event/ev01_1020.xq
hlp_810	0xFA436ED0	0	483	ヘルプ・チュートリアル	既存	0x00001630	seq/event/ev01_1030.xq
hlp_820	0xD16E3D13	0	485	ヘルプ・チュートリアル	既存	0x00001650	seq/event/ev01_1040.xq
hlp_830	0xC8750C52	0	487	ヘルプ・チュートリアル	既存	0x00001670	seq/event/ev01_1050.xq
hlp_835	0xB81FF8DD	0	489	ヘルプ・チュートリアル	既存	0x00001690	seq/event/ev01_1060.xq
hlp_840	0x87349A95	0	491	ヘルプ・チュートリアル	既存	0x000016B0	seq/event/ev01_2030.xq
hlp_850	0x9E2FABD4	0	493	ヘルプ・チュートリアル	既存	0x000016D0	seq/event/ev01_2040.xq
hlp_860	0xB502F817	0	495	ヘルプ・チュートリアル	既存	0x000016F0	seq/event/ev01_3030.xq
hlp_870	0xAC19C956	0	497	ヘルプ・チュートリアル	既存	0x00001710	seq/event/ev01_4020.xq
hlp_880	0x2B81D599	0	499	ヘルプ・チュートリアル	既存	0x00001730	seq/event/ev01_4110.xq
hlp_890	0x329AE4D8	0	501	ヘルプ・チュートリアル	既存	0x00001750	seq/event/ev02_0400.xq
hlp_920	0xD0AC5724	0	507	ヘルプ・チュートリアル	既存	0x000017B0	seq/menu/ResultMenu_006d.xq
hlp_260	0xB8957DC1	0	509	ヘルプ・チュートリアル	追加	0x000017D0	seq/event/ev15_9900.xq
hlp_270	0xA18E4C80	0	511	ヘルプ・チュートリアル	追加	0x000017F0	seq/event/ev15_6700.xq
hlp_280	0x2616504F	0	513	ヘルプ・チュートリアル	追加	0x00001810	seq/event/ev15_9100.xq
hlp_290	0x3F0D610E	0	515	ヘルプ・チュートリアル	追加	0x00001830	seq/event/ev15_8600.xq
hlp_300	0xEF0DB070	0	517	ヘルプ・チュートリアル	追加	0x00001850	seq/event/ev15_9000.xq
hlp_310	0xF6168131	0	519	ヘルプ・チュートリアル	追加	0x00001870	seq/event/ev15_9500.xq
ev16_0400	0xD660E9AC	0	524	ストーリーイベント	追加	0x000018C0	seq/sys/common_trigger_0.01.xq
ev16_0500	0xD7A2839B	0	525	ストーリーイベント	追加	0x000018D0	seq/sys/common_trigger_0.01.xq
ev15_0460	0x06AE3C84	0	526	ストーリーイベント	追加	0x000018E0	seq/sys/common_trigger_0.01.xq
ev16_0600	0xD5E43DC2	0	527	ストーリーイベント	追加	0x000018F0	seq/sys/common_trigger_0.01.xq
ev16_0700	0xD42657F5	0	528	ストーリーイベント	追加	0x00001900	seq/sys/common_trigger_0.01.xq
ev16_0990	0x0F7AC1B6	0	529	ストーリーイベント	追加	0x00001910	seq/sys/common_trigger_0.01.xq
ev17_0250	0x64C6B2FE	0	532	ストーリーイベント	追加	0x00001940	seq/sys/common_trigger_0.01.xq
ev17_0300	0x18732C8C	0	533	ストーリーイベント	追加	0x00001950	seq/sys/common_trigger_0.01.xq
ev15_0470	0x1FB50DC5	0	535	ストーリーイベント	追加	0x00001970	seq/sys/common_trigger_0.01.xq
ev17_0350	0x6504D8C9	0	536	ストーリーイベント	追加	0x00001980	seq/sys/common_trigger_0.01.xq
ev17_0370	0x5732BA4B	0	537	ストーリーイベント	追加	0x00001990	seq/sys/common_trigger_0.01.xq
ev17_0390	0xC9B197C5	0	538	ストーリーイベント	追加	0x000019A0	seq/sys/common_trigger_0.01.xq
ev17_0500	0x1CFE503E	0	541	ストーリーイベント	追加	0x000019D0	seq/sys/common_trigger_0.01.xq
ev17_0700	0x1F7A8450	0	543	ストーリーイベント	追加	0x000019F0	seq/sys/common_trigger_0.01.xq
ev17_0990	0xC4261213	0	544	ストーリーイベント	追加	0x00001A00	seq/sys/common_trigger_0.01.xq
ev01_0210	0x70849F53	0	546	ストーリーイベント	追加	0x00001A10	seq/phs/c01_trigger_0.01.xq
ev01_0260	0x3FC50994	0	547	ストーリーイベント	追加	0x00001A20	seq/phs/c01_trigger_0.01.xq
notebook_bonus_coop_01	0x6E830800	0	550	手帳ボーナス・協力	既存	0x00001A50	seq/menu/NoteBookMenu.xq
notebook_bonus_coop_02	0xF78A59BA	0	551	手帳ボーナス・協力	既存	0x00001A60	seq/menu/NoteBookMenu.xq
notebook_bonus_coop_03	0x808D692C	0	552	手帳ボーナス・協力	既存	0x00001A70	seq/menu/NoteBookMenu.xq
notebook_bonus_coop_04	0x1EE9FC8F	0	553	手帳ボーナス・協力	既存	0x00001A80	seq/menu/NoteBookMenu.xq
notebook_bonus_coop_05	0x69EECC19	0	554	手帳ボーナス・協力	既存	0x00001A90	seq/menu/NoteBookMenu.xq
notebook_bonus_coop_06	0xF0E79DA3	0	555	手帳ボーナス・協力	既存	0x00001AA0	seq/menu/NoteBookMenu.xq
notebook_bonus_pass_01	0xB51A3A4E	0	556	手帳ボーナス・すれちがい	既存	0x00001AB0	seq/menu/NoteBookMenu.xq
notebook_bonus_pass_02	0x2C136BF4	0	557	手帳ボーナス・すれちがい	既存	0x00001AC0	seq/menu/NoteBookMenu.xq
notebook_bonus_pass_03	0x5B145B62	0	558	手帳ボーナス・すれちがい	既存	0x00001AD0	seq/menu/NoteBookMenu.xq
notebook_bonus_pass_04	0xC570CEC1	0	559	手帳ボーナス・すれちがい	既存	0x00001AE0	seq/menu/NoteBookMenu.xq
notebook_bonus_pass_05	0xB277FE57	0	560	手帳ボーナス・すれちがい	既存	0x00001AF0	seq/menu/NoteBookMenu.xq
notebook_bonus_pass_06	0x2B7EAFED	0	561	手帳ボーナス・すれちがい	既存	0x00001B00	seq/menu/NoteBookMenu.xq
story_chara_num	0x0646F45E	6	1	グローバルバイト	既存	0x00005738	seq/sys/phase_set_c01_0.01.xq
soul_create_count	0x3E80ECFC	6	11	グローバルバイト	既存	0x000057C8	seq/menu/SoulCreateMenu.xq
decide_event_skip	0x6A187D8C	7	8	一時ビット	既存	0x00005D48	seq/menu/AddMemberMenu_004a.xq
coop_disable	0x6955F504	7	30	一時ビット	既存	0x00005E48	seq/menu/MatchingMenu_001n.xq
tmp_challenge_mission_exit	0x6809ED1F	7	61	一時ビット	既存	0x00005F08	seq/event/ev15_0500.xq
tmp_gaya_stop	0xC9B326BF	7	73	一時ビット	既存	0x00005FA8	seq/prog_common_007b.xq
tmp_tutorial_equip_item	0x65691C07	7	103	一時ビット	既存	0x000060B8	seq/menu/EquipmentProduceMenu_006b.xq
souvenir_10	0xC5A0EABE	7	120	おみやげ・一時ビット	既存	0x000061B8	seq/menu/YokaiCircleMenu.xq
tmp_shop_sell	0xC99C90E8	8	3	一時バイト	既存	0x000062E0	seq/menu/NoteBookMenu.xq
tmp_shop_id	0xADBA2641	8	4	一時バイト	既存	0x000062F0	seq/menu/NoteBookMenu.xq
tmp_shop_type	0xDEDC17BC	8	5	一時バイト	既存	0x00006300	seq/menu/NoteBookMenu.xq
```

## 7. 大辞典のレジェンド解放

赤猫団 Ver.2.3 の大辞典は、**封印条件を満たしたか、解放済みか、本人が大辞典に登録済みか**を別々の状態として扱う。レジェンド8体は本体RomFSの `data/res/character/legend_config_0.01.cfg.bin` に定義され、更新RomFSには同パスの差し替えがない。大辞典側は更新版の `seq/menu/DictionaryMenu_300n.xq` を解析した。

| 状態 | 参照するデータ | 判定・更新の根拠 |
| --- | --- | --- |
| 封印中 | 封印に対応する8体の大辞典登録完了ビット | `DictionaryMenu_Decide` の命令 `15583` は、必要なPARAM IDを順に `GetGlobalCharaCompFlagCRC` と同じ内部処理に渡す。未登録の枠があれば偽。遭遇済みだけでは満たさない |
| 解放可能 | 必要な8体が登録済みで、本人の解放済みビットが0 | 上記の判定が真の場合、ひかえの空きを確認する。空きがあれば「紋章が光りかがやく…！！」の分岐に進む。ひかえがいっぱいの場合は空きを作るよう表示する |
| 解放済み | レジェンド専用のビット列 | `DictionaryMenu_Decide` の命令 `15581` が、定義末尾の解放添字に対応するビットを読む。真なら「解放済みです。」の分岐に進む |
| 本人の大辞典登録済み | 本人の図鑑番号に対応する登録完了ビット | §1の大辞典共通処理。解放演出の終盤で `15584` が対象の解放済みビットを立てた後、`AddMemberMenuStart` で仲間追加画面に進む。実際の加入は追加画面側が処理する |
| 封印枠の名前表示 | 各枠に付くCFGの0・1値 | `DictionaryMenu_LegendPageUpdate` は、未解放かつ必要妖怪が未登録のときだけこの値で分岐する。値が1なら判明状態の表示、0なら伏せ表示。8体の登録を判定する処理はこの値を参照しない |

解放済みのビット列は保存用のプレイ状態にあり、グループ0のビット型イベントフラグから独立している。下表の定義IDは `FLAG_INFO` 全1,599行と照合し、一致は0件だった。解放判定の添字は `LEGEND_DATA_CONFIG` の末尾にあり、ワード番号 `添字 >> 5`、ワード内のビット番号 `添字 & 31` で参照される。この版の定義は添字0〜7なので、全8体が同じワードの下位8ビットに入る。

通常経路では解放済みの判定が封印条件の判定より先に走る。解放済みなら、ボタンを押したときに解放演出を再開せず「解放済みです。」を表示する。解放ビットの更新から仲間追加までの途中で終了した場合の復帰、セーブが確定する時点、復号済み `game*.yw` 内のセクション番号と正確な位置は未確認。

### 通常プレイでの再解放判定

解放済みの枠を大辞典で選ぶと、`DictionaryMenu_Decide` は「解放済みです。」を表示してページに戻る。この分岐から封印解除や仲間追加には進まない。

| 場面 | XQ32の関数 | 処理 |
| --- | --- | --- |
| 封印に必要なメダルを入手 | `DictionaryMenu_AddMemberMedalUpdate` → `PerformLegendUnlock` | レジェンド枠のメダル表示を更新し、条件がそろったときに解放予告を演出する |
| 未解放の枠で封印を解く | `DictionaryMenu_Decide` → `DictionaryMenu` → `DictionaryLegendRelease` | 条件とひかえの空きを確認してから封印解除に進む。終盤で解放済み状態を更新し、`AddMemberMenuStart` で仲間追加画面を開く |
| 封印解除の演出後 | `PerformLegendEnd` | 大辞典のレジェンドページを再描画し、演出に使った表示を戻す |

本体・更新の両RomFSのアーカイブ索引を統合し、直下のXQ32スクリプト1,047本を展開して確認した。既出の解放状態の更新命令は、本体の `DictionaryMenu_001l.xq` と更新の `DictionaryMenu_300n.xq` の `DictionaryLegendRelease` 内に各1箇所だけあった。通常の大辞典操作で解放済みを取り消す経路はこの照合で確認できなかった。妖怪を逃がした場合や交換後の状態は実機未確認。

`AddMemberMenu_004a.xq` には `IsLegend` と `IsGetMedalLegend` もある。この版では両関数とも定数0を返す。解放済み判定の根拠は `DictionaryMenu_Decide` の分岐と表示文。

### レジェンド8体と解放添字

| 妖怪 | 図鑑番号 | 解放添字 | ビットマスク | 定義ID | 本人のPARAM ID | CFG行位置 |
| --- | ---: | ---: | --- | --- | --- | --- |
| ブシニャン | 383 | 0 | `0x00000001` | `0x8865BE54` | `0x97122416` | `0x0000001C` |
| しゅらコマ | 384 | 1 | `0x00000002` | `0x116CEFEE` | `0x2FAE4373` | `0x00000078` |
| 山吹鬼 | 385 | 2 | `0x00000004` | `0x666BDF78` | `0x1870B341` | `0x000000D4` |
| ネタバレリーナ | 386 | 3 | `0x00000008` | `0xF80F4ADB` | `0x8B4F70B2` | `0x00000130` |
| 花さか爺 | 387 | 4 | `0x00000010` | `0x8F087A4D` | `0x0AC51CAF` | `0x0000018C` |
| うんちく魔 | 388 | 5 | `0x00000020` | `0x16012BF7` | `0xCB271688` | `0x000001E8` |
| イケメン犬 | 389 | 6 | `0x00000040` | `0x61061B61` | `0xB2797BCA` | `0x00000244` |
| やまタン | 390 | 7 | `0x00000080` | `0xF1B906F0` | `0x739B71ED` | `0x000002A0` |

### 封印に必要な64枠

CFGに収録された順。`未登録時の名前表示` は、レジェンドが未解放で、必要妖怪も未登録の場合に使うCFG値。1は判明状態の表示、0は伏せ表示。必要妖怪の名前・図鑑番号は更新版PARAMと `Busters.md` §3 を照合した。

```tsv
レジェンド	枠	必要妖怪	図鑑番号	必要妖怪PARAM ID	未登録時の名前表示
ブシニャン	1	ワンダーニャン	170	0x4467E328	0
ブシニャン	2	ワルニャン	167	0x86CDD574	1
ブシニャン	3	トゲニャン	166	0x1B1AEDCD	1
ブシニャン	4	ジバニャン	153	0xA3A68AA8	1
ブシニャン	5	ルビーニャン	163	0x07E94E3C	0
ブシニャン	6	ロボニャン	131	0x3E71B211	0
ブシニャン	7	メロンニャン	160	0xA37088F1	0
ブシニャン	8	スイカニャン	159	0xDE077CB4	0
しゅらコマ	1	ガリ王子	149	0x5CBA971D	0
しゅらコマ	2	メラメライオン	28	0xEE9A4B0D	1
しゅらコマ	3	あつガルル	150	0x45A1A65C	0
しゅらコマ	4	とらじろう	183	0x7C395A71	0
しゅらコマ	5	万尾獅子	10	0xB25B193D	1
しゅらコマ	6	ズキュキュン太	193	0x56044E9F	0
しゅらコマ	7	ししコマ	180	0x4E0F38F3	1
しゅらコマ	8	三途の犬	312	0x6A742002	0
山吹鬼	1	オオクワノ神	45	0xD2EA2590	0
山吹鬼	2	犬神	91	0x10961195	0
山吹鬼	3	オオツノノ神	130	0x08BF050E	0
山吹鬼	4	百鬼姫	198	0x8D41292C	0
山吹鬼	5	心オバア	242	0xE824B7D3	0
山吹鬼	6	ふじみ御前	333	0xC7F1318D	0
山吹鬼	7	虫歯伯爵	288	0x23C8C136	0
山吹鬼	8	影オロチ	382	0x9CBCBAB9	0
ネタバレリーナ	1	ブリー隊長	27	0xC5CFEDC2	1
ネタバレリーナ	2	フユニャン	39	0x25109AF1	1
ネタバレリーナ	3	でんじん	74	0xC687D1B9	1
ネタバレリーナ	4	鬼食い	46	0x1852D1B6	1
ネタバレリーナ	5	つられたろう丸	377	0xCCEF0A62	1
ネタバレリーナ	6	ミツマタノヅチ	277	0x8F7FF563	1
ネタバレリーナ	7	どんどろ	293	0x268EA4D3	1
ネタバレリーナ	8	いのちとり	47	0x0149E0F7	1
花さか爺	1	ひとまか仙人	271	0x6FA08250	1
花さか爺	2	おもいだ神	357	0xC199CF0A	0
花さか爺	3	絶オジイ	240	0x5098D0B6	0
花さか爺	4	こめ爺	210	0xCAC3310B	1
花さか爺	5	ふくろじじい	236	0x177C6F88	0
花さか爺	6	ヤミまろ	292	0x63A0A70C	0
花さか爺	7	もうせん和尚	55	0x57366B45	1
花さか爺	8	ゾロ目大明神	238	0x60CAF980	0
うんちく魔	1	へこ鬼神	325	0x5A260934	1
うんちく魔	2	あせっか鬼	121	0xAA506F51	0
うんちく魔	3	ドンヨリーヌ	317	0xFF67D898	1
うんちく魔	4	ナガバナナ	375	0x1EA8E886	0
うんちく魔	5	ジャネガブーン	255	0xC6E176A0	0
うんちく魔	6	ウィスベェ	347	0xBCBC282B	0
うんちく魔	7	ハナホ人	60	0x56D24CC6	1
うんちく魔	8	こんがらギャル	345	0xD32C60E4	0
イケメン犬	1	ヒライ神	120	0x47F9DD0A	0
イケメン犬	2	さきがけの助	3	0x725D3499	0
イケメン犬	3	アニ鬼	107	0xFE69CDA0	0
イケメン犬	4	お金ナイダー	221	0xB21FDCD3	1
イケメン犬	5	肉くいおとこ	253	0xDA2EE5B3	0
イケメン犬	6	モテマクール	67	0x34ED0964	1
イケメン犬	7	アカマル	172	0x246A9C1A	0
イケメン犬	8	晴れ男	231	0xDDA23CB7	1
やまタン	1	ヒカリオロチ	48	0xB791E97A	0
やまタン	2	風魔猿	93	0x8495AE22	0
やまタン	3	大やもり	137	0xF4EB24C0	0
やまタン	4	ふぶき姫	197	0x945A186D	0
やまタン	5	イッカク	244	0x53D0ECCD	0
やまタン	6	きらめ鬼	290	0x7B89B397	0
やまタン	7	女郎蜘蛛	338	0xBA49DB47	0
やまタン	8	イザナミ	366	0x728B36C0	0
```

### 参照元

- `legend_config_0.01.cfg.bin` は本体 `yw_a.fa` 内の `0x1D945C74`。928バイト。SHA-256 `454e2ecd8b48eb083620101cec99eae745fd60d8ccb6384d00f02c47765670f4`。
- `DictionaryMenu_300n.xq` の `DictionaryMenu_Decide` は命令表の3256で解放済みを参照し、3264で封印条件を判定する。`DictionaryLegendRelease` は4156で解放状態を更新し、4157で `AddMemberMenuStart` を呼ぶ。番号は当該XQ32の命令表における0始まりの位置。
- 更新版 `seq/prog_common_007b.xq` の `AddMemberMenuStart` と `AddMemberMenuStartEx` が仲間追加画面を呼ぶ。`seq/menu/AddMemberMenu_004a.xq` の `AddMemberMenu` に仲間追加の処理がある。
- 本体RomFSの `data/res/text/menu/mainmenu_text_ja.cfg.bin`（`yw_a.fa` 内の `0x1DDDA0C8`）の `0x00000274` は封印中、`0x0000028C` は紋章、`0x000002A4` はひかえ満杯、`0x000002BC` は解放済みの表示。
