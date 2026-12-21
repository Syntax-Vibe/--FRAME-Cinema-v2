
import requests
import streamlit as st


def ask_ai(question, movie_titles=None):
    api_key = st.secrets.get(
        "IRANROUTER_API_KEY", ""
    )

    base_url = st.secrets.get(
        "IRANROUTER_BASE_URL",
        "https://iranrouter.com/v1"
    ).rstrip("/")

    model = st.secrets.get(
        "IRANROUTER_MODEL", ""
    )

    if not api_key or not model:
        return (
            "کلید ایران‌روتر یا نام مدل "
            "در secrets.toml تنظیم نشده است."
        )

    context = ""
    if movie_titles:
        context = "\n".join(
            f"- {title}"
            for title in movie_titles
        )

    system_prompt = (
        "تو دستیار فارسی CinemaScope هستی. "
        "کار تو پیشنهاد فیلم بر اساس سلیقه کاربر است. "
        "پاسخ‌ها را به فارسی، دوستانه و دقیق بده. "
        "تا جای ممکن فیلم‌های موجود در فهرست "
        "پروژه را پیشنهاد بده و دلیل هر پیشنهاد "
        "را توضیح بده. اطلاعاتی را که نمی‌دانی "
        "از خودت نساز.\n"
        "فهرست فیلم‌های قابل پیشنهاد:\n"
        + context
    )

    try:
        response = requests.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": system_prompt,
                    },
                    {
                        "role": "user",
                        "content": question,
                    },
                ],
            },
            timeout=60,
        )

        response.raise_for_status()

        result = response.json()

        return result["choices"][0]["message"]["content"]

    except requests.HTTPError:
        return (
            "خطای API ایران‌روتر. "
            "کلید، شناسه مدل و اعتبار حساب "
            "را بررسی کن."
        )

    except requests.RequestException:
        return (
            "ارتباط با ایران‌روتر برقرار نشد. "
            "اینترنت یا آدرس API را بررسی کن."
        )

    except (KeyError, IndexError, TypeError):
        return "پاسخ دریافتی از API قابل پردازش نبود."
