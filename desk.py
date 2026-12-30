"""Local file chooser for comparison-only use."""
import json
from pathlib import Path
import webbrowser
from audit import audit, html
from evidence import example


def render(path, result):
    with path.open("x", encoding="utf-8") as f:
        f.write(html(result))


def choose(demo=False):
    from tkinter import filedialog, messagebox
    try:
        if demo:
            data = json.loads(Path(__file__).with_name("votes.json").read_text())
            result = example(data, 0)
        else:
            name = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
            if not name:
                return
            with open(name, "rb") as f:
                result = audit(f.read(2_000_001))
        verdict = result["after"]["status"]
        note.set("수정 전  " + result["before"]["status"] + "    /    수정 후  " + verdict)
        dest = filedialog.asksaveasfilename(title="새 보고서 저장",defaultextension=".html",
                                           filetypes=[("HTML","*.html")])
        if dest:
            if Path(dest).suffix.lower() != ".html":
                raise ValueError("HTML 파일을 지정하세요.")
            render(Path(dest), result)
            webbrowser.open(Path(dest).resolve().as_uri())
    except (OSError, ValueError, RecursionError) as exc:
        note.set("미확인")
        messagebox.showerror("검사 중단",str(exc))


if __name__ == "__main__":
    import tkinter as tk
    root = tk.Tk()
    root.title("HOLMES · 독립 검증실")
    root.configure(bg="#102334", padx=35, pady=30)
    note = tk.StringVar(value="결과는 새 HTML 파일로 저장합니다.")
    for text, size in [("HOLMES",22),("원본과 두 판본을 비교합니다.",13)]:
        tk.Label(root,text=text,bg="#102334",fg="#aff3e9",font=("Malgun Gothic",size)).pack(pady=6)
    for title, command in [("합성 사례와 실제 모델 응답 보기",lambda:choose(True)),("내 JSON 파일 열기",choose)]:
        tk.Button(root,text=title,command=command,pady=9,width=40).pack(pady=7)
    tk.Label(root,textvariable=note,bg="#102334",fg="white").pack(pady=10)
    root.mainloop()
