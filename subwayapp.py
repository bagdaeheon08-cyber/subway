import os
import platform
import requests
import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st
from datetime import date
from dotenv import load_dotenv

# 1. 페이지 기본 설정
st.set_page_config(
    page_title="서울 지하철 승하차 데이터 분석",
    page_icon="🚇",
    layout="wide",
)

# 2. 환경변수(.env) 및 한글 폰트 설정
load_dotenv()
API_KEY = os.getenv("seoulkey") or os.getenv("SEOUL_API_KEY") or "인증키"

system_name = platform.system()
if system_name == "Windows":
    plt.rcParams["font.family"] = "Malgun Gothic"
elif system_name == "Darwin":
    plt.rcParams["font.family"] = "AppleGothic"
else:
    plt.rcParams["font.family"] = "NanumGothic"
plt.rcParams["axes.unicode_minus"] = False

# 화면 깔끔하게 다듬기 (metric 숫자 크기 축소 및 카드 스타일 정돈)
st.markdown(
    """
    <style>
        [data-testid="stMetricValue"] {
            font-size: 1.35rem !important;
            font-weight: 700 !important;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.85rem !important;
            color: #6b7280 !important;
        }
        div[data-testid="stMetric"] {
            background-color: #f8fafc;
            border: 1px solid #e2e8f0;
            padding: 12px 16px;
            border-radius: 10px;
        }
        .section-caption {
            color: #64748b;
            font-size: 0.9rem;
            margin-bottom: 0.5rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def fetch_subway_data(use_ymd: str, api_key: str) -> tuple[pd.DataFrame | None, str | None]:
    """입력한 사용일자(YYYYMMDD)의 지하철 승하차 데이터를 조회합니다."""
    if not api_key or api_key == "인증키":
        return None, "서울 열린데이터광장 인증키(`seoulkey`)가 설정되지 않았습니다. `.env` 파일이나 사이드바 입력을 확인해주세요."

    url = (
        f"http://openapi.seoul.go.kr:8088/{api_key}/json/"
        f"CardSubwayStatsNew/1/1000/{use_ymd}"
    )
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as e:
        return None, f"API 요청 중 문제가 발생했습니다: {e}"
    except ValueError:
        return None, "응답 데이터를 JSON으로 파싱할 수 없습니다."

    service_data = data.get("CardSubwayStatsNew")
    if not service_data or "row" not in service_data:
        result_msg = (
            data.get("RESULT", {}).get("MESSAGE")
            or (service_data.get("RESULT", {}).get("MESSAGE") if isinstance(service_data, dict) else None)
            or "해당 일자의 데이터가 존재하지 않습니다."
        )
        return None, f"데이터를 가져올 수 없습니다 ({result_msg}). 다른 날짜를 선택해주세요."

    df = pd.DataFrame(service_data["row"])
    if df.empty:
        return None, "조회된 행이 없습니다. 다른 날짜를 선택해주세요."

    for col in ["GTON_TNOPE", "GTOFF_TNOPE"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

    for col in ["USE_YMD", "SBWY_ROUT_LN_NM", "SBWY_STNS_NM", "REG_YMD"]:
        if col in df.columns:
            df[col] = df[col].astype(str)

    df["총승객수"] = df["GTON_TNOPE"] + df["GTOFF_TNOPE"]
    df["역명(호선명)"] = df["SBWY_STNS_NM"] + "(" + df["SBWY_ROUT_LN_NM"] + ")"
    return df, None


def create_combo_chart(df: pd.DataFrame, formatted_date: str) -> plt.Figure:
    """역명(호선명) 기준 승하차 인원 상위 10개 항목 이중 y축 조합 그래프를 생성합니다."""
    grouped = (
        df.groupby("역명(호선명)")[["GTON_TNOPE", "GTOFF_TNOPE", "총승객수"]]
        .sum()
        .sort_values(by="총승객수", ascending=False)
    )
    top10 = grouped.head(10)

    fig, ax1 = plt.subplots(figsize=(13, 6.5))
    x = range(len(top10))

    # 총 승객수 세로 막대 그래프 (왼쪽 y축)
    ax1.bar(
        x,
        top10["총승객수"],
        width=0.75,
        color="skyblue",
        edgecolor="steelblue",
        alpha=0.85,
        label="총 승객수",
    )
    ax1.set_ylabel("총 승객수", fontsize=11)
    ax1.tick_params(axis="y")
    ax1.grid(axis="y", linestyle="--", alpha=0.5)

    # 승차/하차 승객수 선 그래프 (오른쪽 y축)
    ax2 = ax1.twinx()
    ax2.plot(
        x,
        top10["GTON_TNOPE"],
        color="crimson",
        marker="o",
        linewidth=2,
        label="승차총승객수",
    )
    ax2.plot(
        x,
        top10["GTOFF_TNOPE"],
        color="forestgreen",
        marker="s",
        linewidth=2,
        label="하차총승객수",
    )
    ax2.set_ylabel("승하차 승객수", fontsize=11)
    ax2.set_ylim(0, 140000)
    ax2.set_yticks(range(0, 140001, 20000))
    ax2.tick_params(axis="y")

    # x축 설정
    ax1.set_xlabel("역명(호선명)", fontsize=11)
    ax1.set_xticks(x)
    ax1.set_xticklabels(top10.index, rotation=45, ha="right", fontsize=10)

    # 그래프 제목
    plt.title(
        f"[{formatted_date} 지하철 역명(호선명) 기준 승하차 인원 상위 10개 항목]",
        fontsize=13,
        pad=14,
    )

    # 범례
    handles1, labels1 = ax1.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(
        handles1 + handles2,
        labels1 + labels2,
        loc="upper right",
        frameon=True,
    )

    plt.tight_layout()
    return fig


def main():
    # --- 사이드바 ---
    with st.sidebar:
        st.header("조회 옵션")
        # 달력 기본값을 항상 이번 달 1일로 설정
        first_day_of_month = date.today().replace(day=1)
        selected_date = st.date_input(
            "사용일자 선택",
            value=first_day_of_month,
            max_value=date.today(),
            format="YYYY-MM-DD",
        )

        manual_key = st.text_input(
            "서울 열린데이터광장 인증키 (선택)",
            value="",
            type="password",
            help=".env의 `seoulkey` 값이 우선 적용됩니다.",
        )

    active_key = manual_key.strip() if manual_key.strip() else API_KEY
    use_ymd = selected_date.strftime("%Y%m%d")
    formatted_date = f"{selected_date.year}년 {selected_date.month:02d}월 {selected_date.day:02d}일"

    # --- 메인영역 ---
    # 1. 제목을 마크다운으로 가로 가운데 정렬 출력
    st.markdown(
        "<h1 style='text-align: center;'>🚇 서울 지하철 승하차 데이터 분석</h1>",
        unsafe_allow_html=True,
    )

    # 2. 제목 아래 expander로 프로젝트 설명서 추가
    with st.expander("프로젝트 설명서를 볼려면 클릭하세요"):
        st.markdown(
            """
            ### 프로젝트 개요
            - **데이터 출처**: 서울 열린데이터광장 `CardSubwayStatsNew` (서울시 지하철 호선별 역별 승하차 인원 정보)
            - **주요 기능**:
              1. 좌측 사이드바 달력에서 **사용일자** 선택 (기본값: 이번 달 1일)
              2. **역명별 총승객수 상위 3개 역** 및 **상위 10개 항목(역명+호선명)** 조합 그래프 확인
              3. **총승객수 통계 요약** 및 **데이터 기본 정보** 확인
            """
        )

    # 3. 구분선(줄 긋기)
    st.divider()

    # 4. 나머지 분석 결과 출력
    with st.spinner(f"{formatted_date} 지하철 승하차 데이터를 불러오는 중입니다..."):
        df, error_msg = fetch_subway_data(use_ymd, active_key)

    if error_msg or df is None:
        st.error(error_msg or "데이터를 불러오지 못했습니다.")
        return

    st.markdown(f"### 📅 조회 일자: {formatted_date} (`{use_ymd}`)")

    # 핵심 1: 역명별 총 승객수 상위 3개역
    st.markdown("#### 1. 역명별 총승객수 상위 3개 역")
    station_top3 = (
        df.groupby("SBWY_STNS_NM")["총승객수"]
        .sum()
        .sort_values(ascending=False)
        .head(3)
    )
    top3_cols = st.columns(3)
    for idx, (station_name, total_cnt) in enumerate(station_top3.items(), start=1):
        top3_cols[idx - 1].metric(
            label=f"{idx}위 · {station_name}",
            value=f"{int(total_cnt):,}명",
        )

    # 핵심 2: 역명(호선명) 기준 상위 10개 항목 이중 y축 조합 그래프
    st.markdown("#### 2. 역명(호선명) 기준 승하차 인원 상위 10개 항목")
    fig = create_combo_chart(df, formatted_date)
    st.pyplot(fig, use_container_width=True)
    plt.close(fig)

    # 보조 정보: 총승객수 통계 요약 & 데이터 기본 정보
    st.markdown("#### 3. 승객수 통계 요약 및 데이터 기본 정보")
    stat1, stat2, stat3 = st.columns(3)
    stat1.metric("최대 총승객수", f"{int(df['총승객수'].max()):,}명")
    stat2.metric("최소 총승객수", f"{int(df['총승객수'].min()):,}명")
    stat3.metric("평균 총승객수", f"{df['총승객수'].mean():,.0f}명")

    info1, info2, info3 = st.columns(3)
    info1.metric("총 수집된 역/노선 수", f"{len(df):,}개")
    info2.metric("결측치", f"{int(df.isnull().sum().sum()):,}개")
    info3.metric("중복 행", f"{int(df.duplicated().sum()):,}개")


if __name__ == "__main__":
    main()

