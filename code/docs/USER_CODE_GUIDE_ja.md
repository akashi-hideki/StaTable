# StaTable ユーザーコード作成ガイド（GUI 図解版）

- **対象バージョン**: StaTable v3.7.0
- **想定読者**: ロール関数やカスタム処理の C 実装を行う組込みエンジニア
- **言語**: [English](USER_CODE_GUIDE_en.md) | [日本語](USER_CODE_GUIDE_ja.md) | [简体中文](USER_CODE_GUIDE_zh.md)

---

## 1. ユーザーコード保護の仕組み

状態遷移表を変更して C コードを再生成しても、以下の **マーカー領域** に書いた実装は自動で保護（マージ）されます：

| マーカー | 配置場所 | 書く内容 |
|---|---|---|
| `/* [[STABLE_USER_CODE_START:<Layer>_<Func>]] */ .. END` | 各ロール関数内 | ロール関数の処理本体（**ロール関数ワークベンチ**から快適に編集） |
| `/* [[STABLE_USER_CODE_START]] */ .. END` | 生成 `.c` ファイル先頭 | 追加の `#include` やファイル内 `#define` |
| `/* [[STABLE_USER_CODE_TAIL_START]] */ .. END` | 生成 `.c` ファイル末尾 | `static` ヘルパー関数や参照テーブル |

生成されるロール関数のシグネチャは全関数共通で固定です：
```c
int RoleFunc_<Layer>_<PascalName>(
    const TransitionContext_<Layer>_t *transition,
    SystemContext_t *ctx
)
```
ユーザーコード領域の直前で以下が自動宣言済みです：
- `from_state`, `event`, `transition_id`（ISR 呼び出し対応の NULL ガード済み）
- グローバル定義変数のローカルポインタ `T *const <var> = &ctx->data.<var>;`（スカラーは `*<var>`、配列は `<var>[i]` で参照・代入）
- `int ret = 0;`（正常／真＝`0`、異常／偽＝`0` 以外（例：`-1`））

---

## 2. ロール関数ワークベンチ（`Ctrl+Shift+R`）での編集方法

ツールバーの **Role functions（`Ctrl+Shift+R`）** を開くと、外部エディタでマーカーを探すことなく関数全体を見ながら実装できます。

![ロール関数ワークベンチ](images/02_role_workbench.png)

### 推奨ワークフロー（ブロック思考）
1. **左ペインで関数を選ぶ**:
   - キーワード検索・層フィルタ・`Stubs only` で未実装関数を絞り込めます。
   - **Float List** で関数一覧をフローティング化すると、Full C Function 画面を横いっぱいに広く使えます（**Dock List** で元に戻せます）。
2. **処理ブロックを組み立てる（`1. Block Outline`）**:
   - 単純な処理は 1 ブロック `Main` のまま書けます（余計なブロックコメントは出力されません）。
   - 複雑な処理は **`+ Add Block`** や **`Preset...`**（`Guard -> Logic -> Output`, `Read -> Process -> Write`）で段階分けします。
   - リスト上のブロックを **ダブルクリック / `F2`** でそのままリネームできます。
3. **選択ブロックのコードを書く（左下エディタ）**:
   - エディタ内で **右クリック**（または **`Insert Symbol...`**）すると、`*var`・`EVENT_<Layer>_...`・リテラル・`from_state`/`event`/`ret = 0;` をカーソル位置へ挿入できます。
   - 入力に合わせて右側の **大型ライブ Full C Function プレビュー** が即座に更新され、編集中のブロックが水色ハイライトされます。

---

## 3. 追加ローカル変数の自動集約（`0. [Locals]`）

**C89 / MISRA C:2012** に沿ってローカル変数宣言を関数先頭にきれいにまとめるため、ブロック内のコードは自動解析されます：

- ブロック内に書いたインライン宣言（例：`int32_t err = *oven_target_temp - *oven_current_temp;`）は自動で先頭 **`0. [Locals]`** へ `int32_t err = 0;` として集約され、ブロック内には代入 `err = ...;` だけが残ります。
- 未宣言ローカル変数への代入（例：`duty_cmd = 50;`）も **ボタン不要で自動検出** し、`0. [Locals]` に `int32_t duty_cmd = 0;` を追加します。
- `static` 変数や定数 `const` は初期化ごと `0. [Locals]` に配置されます。
- **`0. [Locals]`** 行をクリックすれば、いつでも型や初期値を直接編集できます（例：`int32_t duty_cmd = 0;` → `uint8_t duty_cmd = 0U;`）。

---

## 4. 閉じる前の C ビルド文法チェック（`gcc` / `clang`）

**`Validate C`**・**`Save C Body`**、およびダイアログを閉じる際（**`Check & Close`** / `×` / `Esc`）に C ビルド文法チェックが自動実行されます。

![C ビルド文法エラー表示](images/03_role_syntax_error.png)

- 環境に `gcc` / `clang` があれば、プロジェクトの全 `SystemVariables`・`States`・`Events`・`Literals` を含めた翻訳単位で `-std=c99 -fsyntax-only -Wall` による実コンパイル文法チェックを行います（未導入環境でも静的チェックが動作）。
- セミコロン漏れやコロン `:` のタイプミスがあると：
  1. Full Function 上部に **赤いエラーバナー**（ブロック名・行・列・該当コード・`^` ポインタ）を表示。
  2. ブロック一覧に赤字 **`[ERR]`** を表示。
  3. 該当ブロックへ **自動ジャンプ** し、ブロックエディタと Full Function プレビューの **両方** でエラー行を赤ハイライトします。
- 閉じる際にエラーがある場合は **`Stay & Fix`** が既定となり、修正漏れを防ぎます。文法 OK で未保存の変更がある場合は **`Save & Close`** を案内します。

---

## 5. PowerSimBuilder の Python ロジックを C へ反映する

**PowerSimBuilder** でシミュレーション検証したロジックを取り込むには、2 つ目の **Python Reference (PowerSimBuilder)** タブを使います：

![PowerSimBuilder Python 参照](images/04_role_python_ref.png)

1. **`Link PowerSimBuilder...`** から `*_powersim.py` または `.psbrole.json` を指定します（パスは自動記憶されます）。
2. 参照専用の Python コードを確認し、以下のどちらかで C ワークベンチへ取り込みます：
   - **`Draft C from Python (Offline)`** — `self.globals["var"]` → `*var`、`return` → `ret = ...;` をオフライン自動変換し、ローカル変数も `[Locals]` へ集約。
   - **`Port Python -> C with AI...`** — MISRA C:2012 準拠の C コードへ移植するための無料 AI プロンプトを自動生成。

---

## 6. AI 支援による C コード作成（無料プラン対応）

ブロック単位なら **`AI Fill Block...`**、関数全体なら **`AI Prompt (Full)...`** を押すと無料プラン対応の AI プロンプト支援が開きます：

![AI プロンプト支援](images/05_ai_prompt_freeplan.png)

- API キー不要でオフライン生成したプロンプトを**任意の AI チャットツール**（Qwen・DeepSeek 等の国内利用可能な AI サービスや各種無料 Web AI を含む）で利用可能（対応環境では `GEMINI_API_KEY` 無料枠での直接実行も可）。
- AI の返答全文を **`2a. Raw AI Reply`** に貼り付けると、説明文を除いた構文検証済みの C コードだけが **`2b. Extracted Valid Output`** に抽出され、確認して **`Apply C Role Code`** で安全に適用できます。

---

## 7. 設計変更後の安全な再生成

ステートマシンを変更して **Code generation** からコードを再生成する際：

![コード生成ダイアログ](images/09_code_generation.png)

- **Merge: Enabled** になっていることを確認して **Save** を押します。
- 各ロール関数内のユーザーコード（`[Locals]`＋ブロック構成）、ファイル先頭の `#include`、末尾の `TAIL` ヘルパー関数はすべて自動マージで保護されます。

### MISRA C:2012 実装のクイックチェック
- 固定幅整数型（`uint8_t`, `uint16_t`, `int32_t`）と符号なしサフィックス（`0U`, `250U`）を使用する。
- ロール関数内では動的メモリ確保（`malloc`/`free`）や上限のないループを避ける。
- 正常終了時は `ret = 0;`、異常やガード条件不成立時は `0` 以外（例：`ret = -1;`）を設定する。
