# StaTable ピッチデック 骨子

**更新日**: 2026-12-13（v3.7.0 対応）
**用途**: 中国・アジア・グローバル企業への提案スライド（15 枚構成）
**対象**: 経営層・技術責任者・投資判断者

---

## Slide 1: タイトル

**StaTable**
嵌入式状态机设计与 MISRA C:2012 代码生成工具

- 版本: v3.7.0
- 作者: Hideki Akashi
- 发布日期: 2026-12-13
- 官网: https://github.com/akashi-hideki/StaTable
- PyPI: https://pypi.org/project/statable/

---

## Slide 2: 課題（Problem）

### 組込み開発の現状

- 手作業での C コード作成 → 時間とコスト
- MISRA C 準拠の確認 → 多大な工数
- シミュレーション（Python）と実機ファームウェア（C）の乖離
- コード再生成時の手書きコード消失 → 致命的
- 高額な有料 AI / 商用ツールへの導入障壁

### 市場の要求

- MISRA C:2025 新規制
- UNECE R155/R156 サイバーセキュリティ
- 中国 GB 標準の機能安全要件

---

## Slide 3: 解決策（Solution）

### StaTable v3.7.0 の価値提案

1. **表駆動型コード生成（MISRA C:2012 準拠）**
   状態 × 事件行列 → C99 コード自動生成（cppcheck MISRA 検証済み）

2. **PowerSimBuilder 連携・Role 関数ワークベンチ（v3.7.0）**
   シミュレーション検証済み Python を並べて参照し、処理ブロック単位＋リアルタイム `gcc`/`clang` 文法チェック付きで C 実装

3. **無料版 AI ハイブリッド支援（v3.7.0）**
   API キー不要で ChatGPT / Gemini / Claude 無料版を安全活用（コンテキスト自動圧縮＋2 ペイン抽出検証）

4. **UART 通信モニター＆Eclipse 統合（v3.6.0〜）**
   実機変数のリアルタイム監視（`.psblog`）・既存ツールチェーン統合

---

## Slide 4: 製品デモ

### スクリーンショット 4 枚（自動撮影・最新 v3.7.0）

1. **メイン画面**（`01_main_window.png`）— 7 層アーキテクチャ＋Mermaid 状態図
2. **Role 関数ワークベンチ**（`02_role_workbench.png`）— 処理ブロック＋自動 `[Locals]`＋フル C プレビュー
3. **リアルタイム C 文法エラー特定**（`03_role_syntax_error.png`）— `gcc -fsyntax-only` による行・列ハイライト
4. **無料版 AI プロンプト支援**（`05_ai_prompt_freeplan.png`）— 2a 生返答 → 2b クリーン抽出

---

## Slide 5: 技術的優位性

| 項目 | StaTable v3.7.0 | 競合 |
|---|---|---|
| ランタイム依存 | ゼロ | 複数 |
| MISRA C:2012 | ネイティブ | 追加プラグイン |
| Role 関数 C 開発 | 分割ブロック＋リアルタイム `gcc` 検証 | 外部エディタ |
| シミュレーション連携 | PowerSimBuilder 参照＋`.psblog` | ベンダーロックイン |
| AI 支援 | 無料版ハイブリッド内蔵（API キー不要） | 有料オプション |
| 実機 UART モニター | 内蔵（`comm_monitor` + GUI） | 別売ツール |
| 配布・多言語 | 4 言語オフライン EXE（管理者権限不要） | 1〜2 言語 |
| ライセンス | Apache-2.0 | 専有 |

---

## Slide 6: 市場規模

### グローバル組込みツール市場

- 2025 年: 約 59 億 USD
- 2030 年予測: 約 104 億 USD（CAGR 12%）

### 中国・アジア市場

- 成長率: グローバル平均の 1.5 倍
- 主要分野: 車載、医療、産業、スマート家電
- 需要: MISRA C 準拠、オフライン導入、中国語・アジア言語対応、Eclipse 統合

---

## Slide 7: 競合比較

| 項目 | StaTable v3.7.0 | IAR Visual State | Qt |
|---|---|---|---|
| 価格 | 無償（Apache-2.0） | 有償 | 有償 |
| MISRA C:2012 | ネイティブ | 対応 | 対応 |
| ユーザーコード保護 | 対応（GUI ワークベンチ付） | 部分 | 非対応 |
| 無料 AI 支援・UART 監視 | 標準内蔵 | 非対応 | 非対応 |
| 多言語オフライン導入 | EN/简中/繁中/韩 | 非対応 | 部分 |
| 個人〜企業スケーラビリティ | 対応 | 企業向けのみ | 企業向け中心 |

---

## Slide 8: ビジネスモデル

### 3 つの選択肢

1. **買収（Acquisition）**
   - 全 IP、ソースコード、画像付きドキュメント、インストーラの完全譲渡
   - 開発履歴・タイムスタンプ付き

2. **ライセンス（Licensing）**
   - OEM ライセンス（MCU SDK / 商用ツール組込み）
   - 企業ライセンス
   - カスタム開発

3. **合弁（Joint Venture）**
   - 中国・アジア特化機能の共同開発
   - 共同マーケティング・収益分配モデル

---

## Slide 9: 知的財産

### 開発の時系列証明

- RFC 3161 タイムスタンプ（v3.3.0〜v3.5.3 取得済み、v3.6.0〜v3.7.0 タグ記録済み）
- 全コミット履歴（473+ コミット、27 タグ）

### OSS コンプライアンス

- コア依存: ゼロ（AI 支援・Role 関数バックエンド含め標準ライブラリのみ）
- GUI: PySide6（LGPL-3.0、動的リンク）
- パッケージング: PyInstaller（Bootloader Exception）、Inno Setup 6（商用利用可）
- GPL/AGPL 混入なし

### 著作権

- 作者: Hideki Akashi
- ライセンス: Apache-2.0（商用利用可能）

---

## Slide 10: 品質指標

### テスト

- **64 テストスイート / 2065+ PASS / 0 FAIL**
- 7 層 C 生成＋Role 関数の実コンパイル＆実行 E2E 検証済み
- **mypy**: 0 errors

### CI（GitHub Actions）

- **11 ジョブすべて green**（Python 3.10–3.13）
- gcc 厳格モード / ARM Cortex-M4 リンク検証 / MISRA チェック

### 実機・配布検証

- Eclipse 4.41 ARM Cross GCC / QEMU netduinoplus2
- Windows オフラインインストーラ E2E 検証済み（スモークテスト 19/19 PASS）

---

## Slide 11: 中国・アジア市場適合性

### ローカライズ＆導入容易性

- 4 言語オフライン Windows インストーラ（English / 简体中文 / 繁體中文 / 한국어）
- 企業ファイアウォール内でも完全オフライン導入、管理者権限不要
- 画像付き中国語マニュアル・チュートリアル・ユーザーコードガイド＋`demo.gif`

### 統合＆配布

- PowerSimBuilder 連携・Eclipse 4.41 ARM Cross GCC・QEMU 検証・STM32G4 / GD32 対応
- PyPI（`v3.7.0`）＆ GitHub Releases（EXE / ポータブル ZIP）

---

## Slide 12: ロードマップ

### 達成済み（v3.6.0 – v3.7.0）

- UART 通信モニター（`comm_monitor` + SDK + Monitor GUI + `.psblog`）
- PowerSimBuilder 連携 Role 関数ワークベンチ（実 C 構文チェック付）
- Free-Plan ハイブリッド AI プロンプト支援
- 画像付き多言語マニュアル＆4 言語オフライン Windows インストーラ

### 次期（v3.8 – v4.0）

- ユーザー拡張コマンド表（`statable_comm_commands.c`）＆アイドルタイムアウト接続
- STM32H7 / GD32・電源／家電テンプレート拡張
- PowerSimBuilder 双方向コシミュレーション強化

### 長期

- 中国・グローバル主要 IDE との統合
- 機能安全認証サポート（IEC 61508、ISO 26262）

---

## Slide 13: チーム

### 開発者

- **Hideki Akashi**
- 個人開発者
- 元在籍: ルネサス（半導体）
- 前職: 中国企業
- 現職: 電源機器メーカー

### 強み

- 組込みシステムの深い理解
- 日英中の 3 言語対応・中国市場の知見
- テスト駆動の高速開発サイクル（v3.0 → v3.7.0、473+ コミット、64 テストスイート）

---

## Slide 14: 連絡先

- **GitHub**: https://github.com/akashi-hideki/StaTable
- **PyPI**: https://pypi.org/project/statable/
- **Email**: akashi.hideki@gmail.com
- **WeChat**: 個別にご連絡ください

---

## Slide 15: 次のステップ

- 技術デモ（PowerSimBuilder 連携＋実機 UART モニター）の実施
- NDA 締結および技術デューデリジェンス
- ライセンス／OEM／買収条件のご相談
