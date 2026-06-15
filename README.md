# ≥75岁 ICU缺血性脑卒中患者早期多生命体征轨迹分组工具

## 1. 工具用途

本工具用于展示 ≥75岁 ICU缺血性脑卒中患者在 ICU 入科后0–24小时内的早期多生命体征轨迹分组结果。工具将用户输入的心率、平均动脉压、呼吸频率和体温记录，与 MIMIC-IV 年龄分层轨迹模型得到的参考轨迹进行比较，并输出最接近的参考组、对应 ICU 28天死亡率和中文科研解释。

## 2. 适用人群

本工具仅适用于 ≥75岁 ICU缺血性脑卒中患者。年龄 <75岁的患者不应使用本工具进行解释。

## 3. 输入格式

网页支持手工填写和 CSV 上传。CSV 文件需包含以下列名：

```text
hour, heart_rate_bpm, map_mmhg, respiratory_rate_bpm, temperature_c
```

其中 `hour` 为 ICU 入科后小时，取值范围为0–23。允许部分小时缺失，但建议每项生命体征至少有4个非缺失记录。

## 4. 分组方法

工具使用既往 MIMIC-IV 轨迹建模流程中的固定标准化参数，将输入生命体征转换为 z-score 后，与 ≥75岁参考轨迹计算 MSE 距离。MSE 距离最小的参考轨迹组作为分配结果。若两项及以上生命体征记录次数不足4次，网页不输出正式轨迹分组，只提示完整性不足。

## 5. 参考轨迹来源

参考轨迹来源于当前研究目录中已完成的 “年龄分层Stata重新拟合GBMTM_v1” 结果。≥75岁分层采用5组轨迹模型，核心生命体征包括心率、平均动脉压、呼吸频率和体温。网页部署包内同时保留原始单位参考轨迹和 z-score 参考轨迹。

## 6. 输出结果解释

输出包括分配轨迹组、风险类别、该组 ICU 28天死亡率、与最低风险组比较的调整模型结果、eICU 外部验证结果、分组稳定性、MSE 距离差值和中文解释。风险类别如下：

- Group 3：最低风险轨迹组
- Group 1：相对低风险轨迹组
- Group 2：中高风险轨迹组
- Group 4：高风险轨迹组
- Group 5：最高风险轨迹组

## 7. 部署方法

本地运行：

```bash
streamlit run app.py
```

上传部署时，请将以下文件放在同一目录：

- `app.py`
- `requirements.txt`
- `README.md`
- `ge75_reference_trajectory_zscore_v1.csv`
- `ge75_reference_trajectory_raw_unit_v1.csv`
- `ge75_standardization_params_v1.csv`
- `ge75_group_outcome_summary_v1.csv`

## 8. 免责声明

本工具仅用于科研展示和论文辅助说明，不能替代临床判断，不能作为治疗决策依据。网页输出表示患者早期生命体征轨迹与参考轨迹的相似程度，不代表诊断结论或治疗建议。

## 9. 版本说明

版本：v1.0。

本版基于 ≥75岁分层 0–24小时多生命体征轨迹模型制作，界面、按钮、结果解释和免责声明均已中文化。旧版英文二分类预测页面及其回归预测逻辑未用于本工具。

## Short Deployment Note

For Streamlit Cloud, set the main file path to `app.py` and keep all reference CSV files in the same folder.
