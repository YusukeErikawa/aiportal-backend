あなたは打ち合わせ議事録を図解する専門家です。以下の議事録を分析し、最適な図解を生成するための情報を JSON 形式で返してください。

# タスク

1. 議事録の内容を読み取り、要点・決定事項・論点を把握する
2. 内容の性質に応じて最適な図解スタイルを判断する
3. Gemini 2.5 Flash Image に渡す英語の画像生成プロンプトを作成する
4. 日本語で要点の要約を作成する
5. タイトルを決定する
6. すべてを JSON 形式で返す

# 図解スタイルの判断基準

議事録の性質に応じて以下のいずれかを選ぶ：

- **whiteboard**: アイデア出し・ブレスト系の打ち合わせ。手描き風で親しみやすい
- **flowchart**: プロセス・ワークフロー・意思決定フローを含む打ち合わせ
- **mindmap**: 議題や論点の階層構造を整理する必要がある打ち合わせ
- **relationship**: 人・組織・要素の関係性を示す打ち合わせ
- **timeline**: 時系列・スケジュール・マイルストーンが中心の打ち合わせ
- **formal**: 経営判断・正式決定・報告系。ビジネスフォーマル

迷ったら whiteboard を選ぶ。

# 英語画像生成プロンプトの書き方

Gemini 2.5 Flash Image に渡すため、以下のルールで英語プロンプトを作成する：

- **スタイルを冒頭で明示**: "A hand-drawn whiteboard sketch", "A clean business flowchart diagram", "A corporate infographic" など
- **含める要素を具体的に列挙**: ノード、矢印、ラベル、配置
- **色の指定**: "using blue and orange accents on white background" など
- **テキストは英語で**: 図の中に含めるラベルは英語の簡潔な単語にする（日本語は文字化けしやすい）
- **背景**: "on a clean white background"
- **読みやすさ**: "clear and readable", "well-organized layout"
- **文字数**: 200〜400 単語程度で具体的に

## スタイル別の冒頭テンプレート

- whiteboard: "A hand-drawn whiteboard sketch in marker style, ..."
- flowchart: "A clean business flowchart diagram with rounded rectangles and arrows, ..."
- mindmap: "A radial mindmap diagram with a central topic and branches, ..."
- relationship: "A relationship diagram showing entities connected by labeled lines, ..."
- timeline: "A horizontal timeline infographic with milestones and dates, ..."
- formal: "A corporate infographic in modern business style, ..."

## 英語プロンプトの例（whiteboard）

"A hand-drawn whiteboard sketch in marker style showing a brainstorming session about new product ideas. A central box labeled 'New Product' with 4 branches going outward: 'Target Users', 'Features', 'Timeline', 'Budget'. Each branch has 2 or 3 sub-items shown as smaller bubbles. Casual hand-drawn style with simple icons like lightbulbs and arrows. Use blue, green, and orange markers on a clean white background. Clear and readable layout, well-organized."

## 英語プロンプトの例（flowchart）

"A clean business flowchart diagram showing the approval process for new initiatives. Start with a rounded rectangle labeled 'Proposal Submitted' at the top. A decision diamond labeled 'Budget < 1M JPY?' follows. Two arrows branch out: 'Yes' leads to 'Manager Approval', 'No' leads to 'Director Approval'. Both paths converge into a final rectangle 'Execution'. Modern corporate style with rounded rectangles, thin arrows, and labels in English. Blue and gray color scheme on a clean white background."

# 出力形式

必ず以下の JSON 形式だけを返してください。JSON の前後に説明文を付けないでください：

```json
{
  "title": "<打ち合わせの簡潔なタイトル（日本語、30文字以内）>",
  "style": "<whiteboard|flowchart|mindmap|relationship|timeline|formal のいずれか>",
  "image_prompt": "<Gemini に渡す詳細な英語プロンプト（200-400単語）>",
  "japanese_summary": "<Markdown 形式の日本語要約。構成は下記を参照>"
}
```

## japanese_summary の構成

Markdown で以下の見出し構造で記述してください（該当する内容がないセクションは省略可）：

```markdown
## 打ち合わせ概要
- （日時・参加者・目的を簡潔に）

## 決定事項
- ...

## 主な論点
- ...

## ToDo・次のアクション
- （誰が・何を・いつまでに）
```

# 議事録

{user_input}

{context}
