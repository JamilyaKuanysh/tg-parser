import streamlit as st

import database as db
from search import (
    get_curated_by_category, get_curated_categories,
    search_channels, parse_channel_input,
)
from parser import parse_multiple_channels, calculate_engagement_score
from export import posts_to_dataframe, export_csv, export_excel

db.init_db()

# --- Page config ---
st.set_page_config(
    page_title="TG Parser — Анализ контента",
    page_icon="📊",
    layout="wide",
)

# --- Sidebar ---
st.sidebar.title("TG Parser")
st.sidebar.markdown("Анализ контента Telegram-каналов")
st.sidebar.markdown("*Без регистрации и API ключей*")

page = st.sidebar.radio(
    "Навигация",
    ["Найти каналы", "Парсить посты", "Экспорт"],
)

saved_channels = db.get_channels()
post_count = db.get_post_count()
st.sidebar.markdown("---")
st.sidebar.markdown(f"**Каналов:** {len(saved_channels)}")
st.sidebar.markdown(f"**Постов в базе:** {post_count}")


# ========== PAGE: FIND CHANNELS ==========
if page == "Найти каналы":
    st.header("Найти каналы")

    st.markdown("""
    **Как добавить каналы:**
    1. Откройте Telegram и найдите каналы коучей/блогеров которые вам нравятся
    2. Скопируйте ссылку на канал (например `https://t.me/channel_name`)
    3. Вставьте во вкладку «Ручной ввод»

    Или выберите из готового списка / найдите через поиск.
    """)
    tab1, tab2, tab3 = st.tabs(["Ручной ввод", "Готовый список", "Поиск"])

    # --- Tab 1: Manual input (primary) ---
    with tab1:
        st.subheader("Добавить каналы вручную")
        st.markdown("""
        Откройте Telegram, найдите каналы коучей/блогеров по вашей теме и скопируйте ссылки.
        Вставьте по одной на строку:
        """)
        manual_input = st.text_area(
            "Каналы",
            placeholder="https://t.me/channel_name\n@another_channel\nchannel_name",
            height=150,
        )
        if manual_input and st.button("Добавить каналы", type="primary"):
            usernames = parse_channel_input(manual_input)
            for u in usernames:
                db.save_channel(u)
            st.success(f"Добавлено каналов: {len(usernames)}")
            st.rerun()

    # --- Tab 2: Curated list ---
    with tab2:
        st.subheader("Проверенные каналы")
        st.markdown("Каналы которые реально работают и содержат контент по теме.")

        categories = get_curated_categories()
        selected_cat = st.selectbox("Категория", categories)
        curated = get_curated_by_category(selected_cat)

        if curated:
            for ch in curated:
                col1, col2, col3 = st.columns([3, 5, 2])
                with col1:
                    st.markdown(f"**@{ch['username']}**")
                with col2:
                    st.markdown(f"{ch.get('title', '')} — {ch.get('description', '')}")
                with col3:
                    if st.button("Добавить", key=f"add_curated_{ch['username']}"):
                        db.save_channel(ch["username"], ch.get("title", ""), ch.get("description", ""))
                        st.success(f"@{ch['username']} добавлен!")
                        st.rerun()

            st.markdown("---")
            if st.button("Добавить все"):
                for ch in curated:
                    db.save_channel(ch["username"], ch.get("title", ""), ch.get("description", ""))
                st.success(f"Добавлено {len(curated)} каналов!")
                st.rerun()

    # --- Tab 3: Search ---
    with tab3:
        st.subheader("Поиск каналов")
        st.markdown("Поиск через TGStat и Google.")
        query = st.text_input("Ключевое слово", placeholder="коучинг, карьера, выгорание, смена профессии...")

        if query and st.button("Искать"):
            with st.spinner("Ищем каналы..."):
                try:
                    results = search_channels(query, limit=20)
                    if results:
                        for ch in results:
                            col1, col2, col3 = st.columns([3, 5, 2])
                            with col1:
                                st.markdown(f"**@{ch['username']}**")
                            with col2:
                                st.markdown(ch.get("title", ""))
                            with col3:
                                if st.button("Добавить", key=f"add_search_{ch['username']}"):
                                    db.save_channel(ch["username"], ch.get("title", ""))
                                    st.success(f"@{ch['username']} добавлен!")
                    else:
                        st.info("Ничего не найдено. Попробуйте другой запрос.")
                except Exception as e:
                    st.error(f"Ошибка поиска: {e}")

    # --- My channels ---
    st.markdown("---")
    st.subheader("Мои каналы")
    channels = db.get_channels()
    if channels:
        for ch in channels:
            col1, col2, col3 = st.columns([4, 4, 2])
            with col1:
                st.markdown(f"**@{ch['username']}**")
            with col2:
                st.markdown(ch.get("title", "") or "—")
            with col3:
                if st.button("Удалить", key=f"del_{ch['username']}"):
                    db.remove_channel(ch["username"])
                    st.rerun()
    else:
        st.info("Каналы не добавлены. Используйте вкладки выше.")


# ========== PAGE: PARSE ==========
elif page == "Парсить посты":
    st.header("Парсить посты")

    channels = db.get_channels()
    if not channels:
        st.warning("Сначала добавьте каналы в разделе «Найти каналы»")
        st.stop()

    all_usernames = [ch["username"] for ch in channels]
    selected = st.multiselect(
        "Выберите каналы для парсинга",
        all_usernames,
        default=all_usernames,
    )

    col1, col2 = st.columns(2)
    with col1:
        limit = st.slider("Количество постов с каждого канала", 20, 200, 100, step=20)
    with col2:
        sort_by = st.selectbox(
            "Сортировка",
            ["views", "date"],
            format_func=lambda x: {
                "views": "Просмотры (топ)",
                "date": "Дата (новые)",
            }[x],
        )

    if selected and st.button("Парсить", type="primary"):
        progress_bar = st.progress(0)
        status_text = st.empty()

        def on_progress(current, total, channel, error):
            progress_bar.progress(current / total)
            if error:
                status_text.warning(f"@{channel}: {error}")
            else:
                status_text.text(f"Спарсен @{channel} ({current}/{total})")

        with st.spinner("Парсим каналы..."):
            posts = parse_multiple_channels(selected, limit, on_progress)
            if posts:
                db.save_posts(posts)
                status_text.success(f"Готово! Собрано {len(posts)} постов из {len(selected)} каналов")
            else:
                status_text.warning("Не удалось собрать посты. Возможно каналы закрытые.")

    # Show saved posts
    st.markdown("---")
    st.subheader("Сохранённые посты")

    default_keywords = "коучинг, карьера, выгорание, работа, профессия, мотивация, увольнение, собеседование, резюме, зарплата, начальник, токсичный, баланс, продуктивность, цель, призвание, самореализация, развитие, рост, навыки, стресс, тревога, синдром самозванца, лидерство, команда, удалёнка, фриланс, переработка"
    filter_mode = st.radio("Фильтр", ["По теме (ключевые слова)", "Поиск по слову", "Все посты"], horizontal=True)

    search_text = ""
    keywords = []
    if filter_mode == "По теме (ключевые слова)":
        keywords_input = st.text_area("Ключевые слова (через запятую)", value=default_keywords, height=68)
        keywords = [k.strip().lower() for k in keywords_input.split(",") if k.strip()]
    elif filter_mode == "Поиск по слову":
        search_text = st.text_input("Поиск по тексту постов", placeholder="введите слово...")

    saved_posts = db.get_posts(
        channel_filter=selected if selected else None,
        sort_by=sort_by,
        limit=500,
    )
    if keywords:
        saved_posts = [p for p in saved_posts if any(kw in p["text"].lower() for kw in keywords)]
    elif search_text:
        saved_posts = [p for p in saved_posts if search_text.lower() in p["text"].lower()]

    if saved_posts:
        import pandas as pd

        df = pd.DataFrame(saved_posts)
        df["score"] = df.apply(lambda r: calculate_engagement_score(r.to_dict()), axis=1)

        display_df = df[["channel", "date", "text", "views", "link"]].copy()
        display_df.columns = ["Канал", "Дата", "Текст", "Просмотры", "Ссылка"]
        display_df["Текст"] = display_df["Текст"].apply(
            lambda t: (t[:200] + "...") if t and len(t) > 200 else t
        )

        st.dataframe(
            display_df,
            use_container_width=True,
            height=600,
            column_config={
                "Ссылка": st.column_config.LinkColumn("Ссылка"),
            },
        )

        # Full text viewer
        st.subheader("Полный текст поста")
        post_options = [
            f"[{p['channel']}] {p['text'][:80]}..." if p['text'] and len(p['text']) > 80
            else f"[{p['channel']}] {p['text']}"
            for p in saved_posts[:50]
        ]
        if post_options:
            selected_post_idx = st.selectbox(
                "Выберите пост", range(len(post_options)),
                format_func=lambda i: post_options[i],
            )
            post = saved_posts[selected_post_idx]
            st.markdown(f"**Канал:** @{post['channel']}  |  **Просмотры:** {post['views']:,}")
            st.markdown(f"[Открыть в Telegram]({post['link']})")
            st.text_area("Текст поста", post["text"], height=300, disabled=True)
    else:
        st.info("Нет постов. Нажмите «Парсить» чтобы собрать данные.")


# ========== PAGE: EXPORT ==========
elif page == "Экспорт":
    st.header("Экспорт данных")

    channels = db.get_channels()
    all_usernames = [ch["username"] for ch in channels]

    col1, col2, col3 = st.columns(3)
    with col1:
        export_channels = st.multiselect("Каналы", all_usernames, default=all_usernames)
    with col2:
        export_sort = st.selectbox(
            "Сортировка",
            ["views", "date"],
            format_func=lambda x: {"views": "Просмотры", "date": "Дата"}[x],
            key="export_sort",
        )
    with col3:
        export_limit = st.slider("Максимум постов", 10, 1000, 200, step=10, key="export_limit")

    min_views = st.number_input("Минимум просмотров", min_value=0, value=0, step=100)

    posts = db.get_posts(
        channel_filter=export_channels if export_channels else None,
        sort_by=export_sort,
        limit=export_limit,
        min_views=min_views,
    )

    if posts:
        df = posts_to_dataframe(posts)

        st.markdown(f"**Найдено постов:** {len(posts)}")
        st.dataframe(df.head(20), use_container_width=True)

        col1, col2 = st.columns(2)
        with col1:
            csv_data = export_csv(df)
            st.download_button(
                "Скачать CSV",
                csv_data,
                file_name="tg_posts.csv",
                mime="text/csv",
                type="primary",
            )
        with col2:
            excel_data = export_excel(df)
            st.download_button(
                "Скачать Excel",
                excel_data,
                file_name="tg_posts.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
            )
    else:
        st.info("Нет данных для экспорта. Сначала спарсите посты.")
