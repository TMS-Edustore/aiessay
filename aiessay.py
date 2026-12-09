import pandas as pd
from flask import Flask, request, send_file, render_template, jsonify
from io import BytesIO
import json
import re
from openai import OpenAI

app = Flask(__name__)

# Initialize OpenAI client
# client = OpenAI(api_key="YOUR_OPENAI_API_KEY_HERE")
client = OpenAI(api_key="")


# Utility: Extract JSON from AI response
def extract_json(text):
    try:
        # Remove markdown ```json ... ```
        text = re.sub(r"```[\w]*\n(.*?)\n```", r"\1", text, flags=re.DOTALL).strip()
        json_match = re.search(r"\{.*\}", text, re.DOTALL)
        if json_match:
            return json.loads(json_match.group(0))
    except json.JSONDecodeError:
        return None
    return None

# Bulk grading: all questions for one student at once
def mark_all_answers(student_answers, teacher_answers):
    try:
        instruction = """
            You are grading multiple student answers.

            Rules:
            1. Grade each answer from 0 to 10.
            2. 99% similarity = 10.
            3. Partial = reduce marks.
            4. Unrelated = 0.
            5. Reason must be 10 words or less.
            6. No response = 0.

            Return JSON only in this format:

            {
            "results": [
                {"score": X, "reason": "Reason here"},
                {"score": X, "reason": "Reason here"}
            ]
            }
            """

        # Prepare the Q&A text for GPT
        qa_text = ""
        for i, (student, teacher) in enumerate(zip(student_answers, teacher_answers)):
            if pd.isna(student):
                student = ""
            qa_text += f"\nQuestion {i+1}\nStaff Answer: {teacher}\nStudent Answer: {student}\n"

        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            temperature=0.2,
            messages=[
                {"role": "system", "content": instruction},
                {"role": "user", "content": qa_text}
            ]
        )

        response_text = completion.choices[0].message.content.strip()
        response_data = extract_json(response_text)

        if not response_data:
            # fallback: return zeros
            return [{"score": 0, "reason": "AI failed to return JSON"} for _ in student_answers]

        return response_data.get("results", [])

    except Exception as e:
        print("Bulk grading error:", e)
        return [{"score": 0, "reason": str(e)} for _ in student_answers]

# Flask Routes
@app.route('/')
def index():
    return render_template('index3.html')

@app.route('/readfile', methods=['POST'])
def readfile():
    try:
        uploaded_file = request.files.get('file')
        if not uploaded_file or uploaded_file.filename == '':
            return jsonify({
                "status": "error",
                "message": "No file uploaded or selected"  
            }), 400

        df = pd.read_excel(BytesIO(uploaded_file.read()))
        df.columns = df.columns.str.lower()
        filename = uploaded_file.filename.rsplit('.', 1)[0]

        # Detect name column and question columns
        name_column = None
        response_columns = []
        for col in df.columns:
            if "name" in col.lower():
                name_column = col
            elif "timestamp" not in col.lower():
                response_columns.append(col)

        if not name_column or not response_columns:
            return "Missing name or question columns", 400

        # Extract teacher answers
        teacher_answers = {}
        for _, row in df.iterrows():
            if str(row[name_column]).strip().lower() == "teacher":
                for j, col in enumerate(response_columns):
                    teacher_answers[j] = row[col]

        if not teacher_answers:
            return "No teacher answers found", 400

        # Prepare score/reason columns
        for j in range(len(response_columns)):
            df[f"score_{j+1}"] = ""
            df[f"reason_{j+1}"] = ""

        df['total_score'] = ""
        df['percentage'] = ""

        # Grade each student (all questions at once)
        for i, row in df.iterrows():
            if str(row[name_column]).strip().lower() != "teacher":
                student_answers = [row[col] if not pd.isna(row[col]) else "" for col in response_columns]
                teacher_list = [teacher_answers[j] for j in range(len(response_columns))]

                results = mark_all_answers(student_answers, teacher_list)

                total_score = 0
                for j, result in enumerate(results):
                    score = result.get("score", 0)
                    reason = result.get("reason", "")
                    if isinstance(score, (int, float)):
                        total_score += score

                    df.at[i, f"score_{j+1}"] = score
                    df.at[i, f"reason_{j+1}"] = reason

                # Total and percentage
                max_score = len(response_columns) * 10
                percentage = (total_score / max_score) * 100 if max_score > 0 else 0
                df.at[i, "total_score"] = total_score
                df.at[i, "percentage"] = f"{percentage:.1f}%"

        # # Save to Excel
        # output_file = BytesIO()
        # df.to_excel(output_file, index=False)
        # output_file.seek(0)

        # return send_file(output_file, download_name=f"{filename}_graded.xlsx", as_attachment=True)
        save_path = f"{filename}_graded.xlsx"
        df.to_excel(save_path, index=False)
        return jsonify({
            "status": "success",
            "filename": save_path
            })

    except Exception as e:
        return f"Error: {str(e)}", 500


if __name__ == "__main__":
    app.run(debug=True)