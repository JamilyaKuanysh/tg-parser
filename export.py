import pandas as pd
from io import BytesIO
from parser import calculate_engagement_score


def posts_to_dataframe(posts):
    if not posts:
        return pd.DataFrame()

    df = pd.DataFrame(posts)

    df["score"] = df.apply(
        lambda row: calculate_engagement_score(row.to_dict()), axis=1
    )

    df["text_short"] = df["text"].apply(
        lambda t: (t[:500] + "...") if len(t) > 500 else t
    )

    column_order = [
        "channel", "date", "text_short", "views", "forwards",
        "reactions_count", "replies_count", "score", "link", "text",
    ]
    existing = [c for c in column_order if c in df.columns]
    df = df[existing]

    column_names = {
        "channel": "Канал",
        "date": "Дата",
        "text_short": "Текст (превью)",
        "views": "Просмотры",
        "forwards": "Репосты",
        "reactions_count": "Реакции",
        "replies_count": "Комментарии",
        "score": "Engagement Score",
        "link": "Ссылка",
        "text": "Полный текст",
    }
    df = df.rename(columns=column_names)

    return df


def export_csv(df):
    return df.to_csv(index=False).encode("utf-8-sig")


def export_excel(df):
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Посты")
        worksheet = writer.sheets["Посты"]
        for column_cells in worksheet.columns:
            max_length = max(len(str(cell.value or "")) for cell in column_cells)
            adjusted_width = min(max_length + 2, 50)
            worksheet.column_dimensions[column_cells[0].column_letter].width = adjusted_width
    return output.getvalue()
