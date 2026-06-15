# -*- coding: utf-8 -*-
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st


st.set_page_config(
    page_title="≥75岁 ICU缺血性脑卒中患者早期多生命体征轨迹分组工具",
    layout="wide",
)

plt.rcParams["font.sans-serif"] = [
    "Microsoft YaHei",
    "SimHei",
    "Noto Sans CJK SC",
    "Arial Unicode MS",
    "DejaVu Sans",
]
plt.rcParams["axes.unicode_minus"] = False

APP_DIR = Path(__file__).resolve().parent

VITALS = {
    "heart_rate": {"csv_column": "heart_rate_bpm", "cn": "心率", "unit": "bpm", "plot_title": "心率（bpm）"},
    "map": {"csv_column": "map_mmhg", "cn": "平均动脉压", "unit": "mmHg", "plot_title": "平均动脉压（mmHg）"},
    "respiratory_rate": {"csv_column": "respiratory_rate_bpm", "cn": "呼吸频率", "unit": "次/分", "plot_title": "呼吸频率（次/分）"},
    "temperature": {"csv_column": "temperature_c", "cn": "体温", "unit": "°C", "plot_title": "体温（°C）"},
}

CN_COLUMNS = {
    "hour": "小时",
    "heart_rate_bpm": "心率（bpm）",
    "map_mmhg": "平均动脉压（mmHg）",
    "respiratory_rate_bpm": "呼吸频率（次/分）",
    "temperature_c": "体温（°C）",
}
EN_COLUMNS = {value: key for key, value in CN_COLUMNS.items()}

REQUIRED_COLUMNS = ["hour"] + [meta["csv_column"] for meta in VITALS.values()]


@st.cache_data
def load_reference_files():
    z_ref = pd.read_csv(APP_DIR / "ge75_reference_trajectory_zscore_v1.csv")
    raw_ref = pd.read_csv(APP_DIR / "ge75_reference_trajectory_raw_unit_v1.csv")
    std = pd.read_csv(APP_DIR / "ge75_standardization_params_v1.csv")
    outcome = pd.read_csv(APP_DIR / "ge75_group_outcome_summary_v1.csv")
    return z_ref, raw_ref, std, outcome


def empty_input_table() -> pd.DataFrame:
    data = {"hour": list(range(24))}
    for meta in VITALS.values():
        data[meta["csv_column"]] = [np.nan] * 24
    return pd.DataFrame(data)


def reference_example(raw_ref: pd.DataFrame, group: int) -> pd.DataFrame:
    rows = []
    for hour in range(24):
        row = {"hour": hour}
        for vital_name, meta in VITALS.items():
            value = raw_ref[
                (raw_ref["trajectory_group"].astype(int).eq(group))
                & (raw_ref["hour"].astype(int).eq(hour))
                & (raw_ref["vital_sign"].astype(str).eq(vital_name))
            ]["mean_raw"].iloc[0]
            row[meta["csv_column"]] = round(float(value), 2)
        rows.append(row)
    return pd.DataFrame(rows)


def normalize_input_table(df: pd.DataFrame) -> pd.DataFrame:
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError("CSV 文件缺少必要列：" + "，".join(missing))
    clean = df[REQUIRED_COLUMNS].copy()
    for col in REQUIRED_COLUMNS:
        clean[col] = pd.to_numeric(clean[col], errors="coerce")
    clean = clean[clean["hour"].between(0, 23, inclusive="both")]
    clean["hour"] = clean["hour"].astype(int)
    clean = clean.drop_duplicates(subset=["hour"], keep="first")
    clean = clean.set_index("hour").reindex(range(24)).reset_index().rename(columns={"index": "hour"})
    return clean


def completeness_counts(df: pd.DataFrame) -> dict[str, int]:
    return {
        vital_name: int(df[meta["csv_column"]].notna().sum())
        for vital_name, meta in VITALS.items()
    }


def completeness_message(counts: dict[str, int]) -> tuple[str, str, list[str]]:
    low_items = [VITALS[name]["cn"] for name, count in counts.items() if count < 4]
    if not low_items:
        return "success", "数据完整性基本满足轨迹分组要求。", low_items
    if len(low_items) == 1:
        return "warning", "该生命体征记录次数不足4次，轨迹分组结果可能不稳定，请谨慎解释。", low_items
    return "error", "生命体征记录完整性不足，建议补充数据后再进行轨迹分组。本次结果仅供演示参考。", low_items


def standardize_patient(df: pd.DataFrame, std: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, row in df.iterrows():
        hour = int(row["hour"])
        for vital_name, meta in VITALS.items():
            raw_value = pd.to_numeric(row.get(meta["csv_column"]), errors="coerce")
            if pd.isna(raw_value):
                continue
            param = std[std["vital_sign"].astype(str).eq(vital_name)].iloc[0]
            z_value = (float(raw_value) - float(param["mean"])) / float(param["sd"])
            rows.append(
                {
                    "hour": hour,
                    "vital_sign": vital_name,
                    "value_raw": float(raw_value),
                    "z_value": z_value,
                }
            )
    return pd.DataFrame(rows)


def compute_mse(patient_long: pd.DataFrame, z_ref: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for group in sorted(z_ref["trajectory_group"].dropna().astype(int).unique()):
        ref_group = z_ref[z_ref["trajectory_group"].astype(int).eq(group)]
        merged = patient_long.merge(
            ref_group[["hour", "vital_sign", "mean_z"]],
            on=["hour", "vital_sign"],
            how="inner",
        )
        if merged.empty:
            mse = np.nan
            n_points = 0
        else:
            mse = float(np.mean((merged["z_value"] - merged["mean_z"]) ** 2))
            n_points = int(merged.shape[0])
        rows.append({"trajectory_group": group, "mse": mse, "n_points": n_points})
    return pd.DataFrame(rows).sort_values("mse")


def plot_trajectory(df: pd.DataFrame, raw_ref: pd.DataFrame, assigned_group: int):
    fig, axes = plt.subplots(2, 2, figsize=(13, 8), sharex=True)
    axes = axes.flatten()
    colors = {1: "#2C7FB8", 2: "#41B6C4", 3: "#238B45", 4: "#F28E2B", 5: "#C83232"}
    for ax, (vital_name, meta) in zip(axes, VITALS.items()):
        ax.plot(
            df["hour"],
            df[meta["csv_column"]],
            color="#111111",
            marker="o",
            linewidth=2.8,
            label="当前患者",
        )
        for group in sorted(raw_ref["trajectory_group"].dropna().astype(int).unique()):
            ref = raw_ref[
                (raw_ref["trajectory_group"].astype(int).eq(group))
                & (raw_ref["vital_sign"].astype(str).eq(vital_name))
            ].sort_values("hour")
            width = 2.5 if group == assigned_group else 1.3
            alpha = 0.95 if group == assigned_group else 0.45
            ax.plot(
                ref["hour"],
                ref["mean_raw"],
                color=colors.get(group, "#777777"),
                linewidth=width,
                alpha=alpha,
                label=f"Group {group}参考轨迹",
            )
        ax.set_title(meta["plot_title"])
        ax.set_xlabel("ICU入科后小时")
        ax.grid(alpha=0.25)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, frameon=False)
    fig.suptitle("患者生命体征轨迹与参考轨迹对比", fontsize=16, y=0.98)
    fig.tight_layout(rect=[0, 0.08, 1, 0.94])
    return fig


def plot_mse(mse_df: pd.DataFrame, assigned_group: int):
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    labels = [f"Group {int(g)}" for g in mse_df["trajectory_group"]]
    colors = ["#C83232" if int(g) == assigned_group else "#8EA4B8" for g in mse_df["trajectory_group"]]
    ax.bar(labels, mse_df["mse"], color=colors)
    ax.set_title("患者轨迹与各参考组的 MSE 距离")
    ax.set_xlabel("轨迹组")
    ax.set_ylabel("MSE 距离")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    return fig


def make_download_row(patient_id, age, assigned_group, outcome_row, mse_df, second_diff, warning_text):
    mse_values = {f"mse_group{int(row.trajectory_group)}": row.mse for row in mse_df.itertuples()}
    data = {
        "patient_id": patient_id,
        "age": age,
        "assigned_group": f"Group {assigned_group}",
        "risk_category": outcome_row["risk_category_cn"],
        "group_mortality": outcome_row["icu_28d_mortality_percent"],
        "nearest_second_mse_difference": second_diff,
        "completeness_warning": warning_text,
        "interpretation_cn": outcome_row["interpretation_cn"],
    }
    for group in range(1, 6):
        data[f"mse_group{group}"] = mse_values.get(f"mse_group{group}", np.nan)
    ordered = [
        "patient_id",
        "age",
        "assigned_group",
        "risk_category",
        "group_mortality",
        "mse_group1",
        "mse_group2",
        "mse_group3",
        "mse_group4",
        "mse_group5",
        "nearest_second_mse_difference",
        "completeness_warning",
        "interpretation_cn",
    ]
    return pd.DataFrame([{key: data.get(key) for key in ordered}])


z_ref, raw_ref, std, outcome = load_reference_files()

if "input_df" not in st.session_state:
    st.session_state["input_df"] = empty_input_table()

with st.sidebar:
    st.header("研究概况")
    st.markdown(
        """
- 适用人群：≥75岁 ICU缺血性脑卒中患者
- 时间窗：ICU入科后0–24小时
- 生命体征：心率、平均动脉压、呼吸频率、体温
- 分组方法：与 MIMIC-IV 参考轨迹计算 MSE 距离
- 结局展示：ICU 28天死亡率
- 版本：v1.0
"""
    )
    st.subheader("注意事项")
    st.info("本工具为科研展示版本，结果仅表示患者早期生命体征轨迹与参考轨迹的相似程度，不代表临床诊断或治疗建议。")

st.title("≥75岁 ICU缺血性脑卒中患者早期多生命体征轨迹分组工具")
st.caption("基于 MIMIC-IV 年龄分层 0–24小时多生命体征轨迹模型的科研展示工具")
st.warning("本工具仅用于科研展示和论文辅助说明，不能替代临床判断，不能作为治疗决策依据。")

st.header("患者基本信息")
col_id, col_age = st.columns([2, 1])
with col_id:
    patient_id = st.text_input("患者编号（可选）", value="")
with col_age:
    age = st.number_input("年龄", min_value=0.0, max_value=120.0, value=75.0, step=1.0)
st.info("本工具仅适用于 ≥75岁患者。若年龄 <75岁，请勿使用本工具进行解释。")

st.header("0–24小时生命体征输入")
st.write("请填写 ICU 入科后0–24小时内的生命体征记录。允许部分小时缺失，但建议每项生命体征至少有4个非缺失记录。")
with st.expander("CSV 上传说明", expanded=False):
    st.write("如使用 CSV 上传，请文件包含以下列名：")
    st.code("hour, heart_rate_bpm, map_mmhg, respiratory_rate_bpm, temperature_c")
    st.write("其中 hour 为 0–23。")

button_cols = st.columns(4)
with button_cols[0]:
    if st.button("使用低风险示例", use_container_width=True):
        st.session_state["input_df"] = reference_example(raw_ref, 3)
with button_cols[1]:
    if st.button("使用高风险示例", use_container_width=True):
        st.session_state["input_df"] = reference_example(raw_ref, 5)
with button_cols[2]:
    if st.button("清空/重置输入", use_container_width=True):
        st.session_state["input_df"] = empty_input_table()

uploaded = st.file_uploader("上传 CSV 文件（可选）", type=["csv"])
if uploaded is not None:
    try:
        uploaded_df = pd.read_csv(uploaded)
        st.session_state["input_df"] = normalize_input_table(uploaded_df)
        st.success("CSV 文件已读取。")
    except Exception as exc:
        st.error(f"CSV 文件读取失败：{exc}")

display_df = st.session_state["input_df"].rename(columns=CN_COLUMNS)
edited_display = st.data_editor(
    display_df,
    hide_index=True,
    use_container_width=True,
    num_rows="fixed",
    column_config={
        "小时": st.column_config.NumberColumn("小时", min_value=0, max_value=23, step=1, disabled=True),
        "心率（bpm）": st.column_config.NumberColumn("心率（bpm）", min_value=0.0, max_value=250.0, step=0.1),
        "平均动脉压（mmHg）": st.column_config.NumberColumn("平均动脉压（mmHg）", min_value=0.0, max_value=200.0, step=0.1),
        "呼吸频率（次/分）": st.column_config.NumberColumn("呼吸频率（次/分）", min_value=0.0, max_value=80.0, step=0.1),
        "体温（°C）": st.column_config.NumberColumn("体温（°C）", min_value=20.0, max_value=45.0, step=0.1),
    },
)
st.session_state["input_df"] = normalize_input_table(edited_display.rename(columns=EN_COLUMNS))

st.header("数据完整性检查")
counts = completeness_counts(st.session_state["input_df"])
count_cols = st.columns(4)
for col, (vital_name, count) in zip(count_cols, counts.items()):
    with col:
        st.metric(f"{VITALS[vital_name]['cn']}记录次数", count)
message_level, completeness_text, low_items = completeness_message(counts)
if message_level == "success":
    st.success(completeness_text)
elif message_level == "warning":
    st.warning(completeness_text + " 不足项目：" + "、".join(low_items))
else:
    st.error(completeness_text + " 不足项目：" + "、".join(low_items))

run = st.button("运行轨迹分组", type="primary", use_container_width=True)

if run:
    if age < 75:
        st.error("本工具仅适用于 ≥75岁患者。当前年龄 <75岁，因此不输出轨迹分组结果。")
        st.stop()
    if message_level == "error":
        st.error("生命体征记录完整性不足，当前输入不输出正式轨迹分组结果。")
        st.stop()
    patient_long = standardize_patient(st.session_state["input_df"], std)
    if patient_long.empty:
        st.error("当前没有可用于分组的生命体征记录。")
        st.stop()

    mse_df = compute_mse(patient_long, z_ref)
    if mse_df["mse"].isna().all():
        st.error("当前输入无法与参考轨迹计算 MSE 距离。")
        st.stop()

    assigned_group = int(mse_df.iloc[0]["trajectory_group"])
    nearest_mse = float(mse_df.iloc[0]["mse"])
    second_mse = float(mse_df.iloc[1]["mse"])
    second_diff = second_mse - nearest_mse
    stability = "分组稳定性较好" if second_diff / max(second_mse, 1e-9) >= 0.05 else "最近两组距离接近，请谨慎解释"
    outcome_row = outcome[outcome["trajectory_group"].astype(int).eq(assigned_group)].iloc[0]

    st.header("轨迹分组结果")
    result_cols = st.columns(3)
    with result_cols[0]:
        st.metric("分配轨迹组", f"Group {assigned_group}")
        st.write(f"风险类别：{outcome_row['risk_category_cn']}")
    with result_cols[1]:
        st.metric("该组 ICU 28天死亡率", outcome_row["icu_28d_mortality_percent"])
        st.write(f"与最低风险组比较：{outcome_row['comparison_lowest_cn']}")
    with result_cols[2]:
        st.metric("最近轨迹组与第二近轨迹组 MSE 差值", f"{second_diff:.4f}")
        st.write(f"分组稳定性：{stability}")

    st.write(f"外部验证结果：{outcome_row['external_validation_cn']}")
    st.subheader("结果解释")
    st.write(outcome_row["interpretation_cn"])

    st.pyplot(plot_trajectory(st.session_state["input_df"], raw_ref, assigned_group), clear_figure=True)
    st.pyplot(plot_mse(mse_df, assigned_group), clear_figure=True)

    st.subheader("MSE 距离明细")
    mse_show = mse_df.copy()
    mse_show["轨迹组"] = mse_show["trajectory_group"].map(lambda x: f"Group {int(x)}")
    mse_show["MSE 距离"] = mse_show["mse"].map(lambda x: f"{x:.5f}")
    st.dataframe(mse_show[["轨迹组", "MSE 距离", "n_points"]].rename(columns={"n_points": "参与计算的数据点数"}), hide_index=True, use_container_width=True)

    download_df = make_download_row(
        patient_id=patient_id,
        age=age,
        assigned_group=assigned_group,
        outcome_row=outcome_row,
        mse_df=mse_df,
        second_diff=second_diff,
        warning_text=completeness_text,
    )
    st.download_button(
        "下载结果汇总",
        data=download_df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig"),
        file_name="ge75_trajectory_assignment_result.csv",
        mime="text/csv",
        use_container_width=True,
    )
