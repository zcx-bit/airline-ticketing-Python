# Pricing Service Notes

Milestone 7 先没有把 pricing 独立拆成单独 FastAPI 服务。

当前实现方式：
- 训练 / 模型注册 / 在线推理都先落在 Django 单体内的 `apps.pricing`
- 这样能最快接入现有 Offer 链路，并保证 `Search -> Offer -> Hold -> Order ...` 这一条链完整可跑

后续如果要独立拆分，可以优先拆这几块：
- feature retrieval
- model registry
- inference API
- training pipeline / scheduled retraining

当前保留这个目录，主要是为了给后续“独立 pricing inference service”留扩展位。
