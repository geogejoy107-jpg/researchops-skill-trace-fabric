# 项目简介

ResearchOps Skill & Trace Fabric 面向科研协作中“能执行、难复核、风险动作难治理”的
共性问题。系统以 AgentTeams v1.2.2 为多 Agent 协同基点，由研究负责人、协议规划、
训练执行、故障恢复、证据审计 5 类 Agent 调用 7 个版本化 Skill，完成问题拆解、协议
冻结、审批执行、异常恢复、证据评估与经验沉淀。AgentOps MIS 负责任务、权限、
PreparedAction、人工审批和审计，Research Lab 负责实验协议与科学结论门禁。Phase B
已实现本地多会话、多模型参考运行时、受限工具与权限交集、RuntimeEvent、确定性
TraceBundle 和只读回放；1450 项核心静态检查、86 项运行时检查、27 类语义攻击及 7 条
端到端链路全部通过。系统仅保存摘要、对象引用和哈希，不保存原始提示词、对话、密钥
或思维链。当前不宣称 live AgentTeams、真实模型或生产运行；独立交互 Demo 仅用于展示
治理流程与只读回放，不接入真实服务。下一阶段将完成 live 适配与受控部署验证。

Status: **implemented locally; live integration pending**. Length: under 500 Chinese-character-equivalent characters.
