# ADR 0001: 问题界定重开、文献重搜与下游过期（stale）级联策略

- **状态**：已接受（2026-12-16）

## 背景

系统早期在问题界定批准后会将 LangGraph 图推进到 `END`，且文献检索工作流在进入筛选后无法退回检索策略。实际研究过程中，用户常需要在下游阶段发现问题界定偏差或检索结果为空/不足时返回调整。

## 决策

1. **重开保留历史与下游产物，不清空数据**：
   - `ProjectWorkflow.reopen_problem_frame` 将已批准的问题界定退回 `problem_frame_review`，保留 `problem_frame_history` 与 `review_history`，并同步将 LangGraph 检查点拨回 `review_problem_frame` 之前的中断点。
   - 下游已产生的证据、实验、准备、数据集、分析、建议及其上传的 PDF/CSV 全部保留；上游哈希变更后通过现有的 `stale` 机制标记为过期，阻止继续审批或导出，直至用户逐级确认或重新生成。
2. **文献阶段绑定问题界定哈希并支持随时追加重搜**：
   - `EvidenceReview` 保存 `source_problem_frame_hash` 与 `stale` 状态。上游问题界定修改后，`EvidenceReview` 标为 `stale`，支持“按新问题重新生成检索策略”或“人工微调/确认沿用现有策略”两种恢复路径。
   - `reopen_search_plan` 允许在筛选阶段随时退回修改检索策略；再次检索时按规范化 DOI 与标题去重并追加合并新候选，保留所有已有筛选决定、PDF 附件及已提取/评价的证据条目。

## 权衡与代价

- 选择“追加合并 + `stale` 标记”而非“清空下游重来”，避免了误操作丢失已上传的 PDF、数据集和人工标注成本。
- 代价是 `EvidenceReview` 需维护兼容旧记录的 `source_problem_frame_hash`（旧记录字段为 `None` 时仅在问题界定被重开后才标为 `stale`）。
