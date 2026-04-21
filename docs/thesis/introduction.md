# INTRODUCTION
## Background of the study

Domestic Resource Mobilization (DRM) is central to economic sovereignty, fiscal sustainability, and long-term development in emerging economies (IMF, 2023; World Bank, 2024). In Kenya, the Kenya Revenue Authority (KRA) has implemented extensive digital tax reforms, including iTax for taxpayer registration and filing, eTIMS for real-time VAT invoice capture, iCMS, and RECTS, to improve compliance and revenue administration (KRA, 2024). However, despite SMEs accounting for approximately 98% of registered businesses and contributing significantly to employment and GDP, they remain disproportionately under-taxed, with Kenya’s VAT Gap estimated at 38% due to under-declaration, inaccurate reporting, delayed filings, and systemic compliance weaknesses (IMF, 2023; OECD, 2025; Kariuki, 2022). While digitization has improved transactional data capture, these platforms operate as information silos that prevent real-time cross-validation between VAT and income tax declarations, allowing inconsistencies between eTIMS invoices and iTax returns to persist undetected (OECD, 2025). Globally, tax administrations are increasingly leveraging data analytics and artificial intelligence to transition from reactive audits to risk-based compliance models that emphasize anomaly detection and explainable decision support (Alexopoulos et al., 2021; Chen et al., 2022). In this context, Tax360 is proposed as a prototype compliance analytics system that integrates multi-source SME tax data to generate a 360-degree compliance profile with a risk-weighted analytical view using statistical and machine-learning–based anomaly detection on simulated datasets.

## Problem Statement

Despite significant investments in digital tax infrastructure, Kenya’s current compliance framework lacks integrated cross-validation logic between eTIMS (real-time invoicing) and iTax (periodic declarations). This absence of automated reconciliation enables sophisticated VAT and income tax evasion schemes to persist, including:
Nil-Filer Deception, where businesses issue digital invoices but declare zero income or VAT liability;
Ghost Invoicing, involving fraudulent claims for input VAT refunds based on fictitious or inflated transactions;
Missing Trader Fraud, where registered PIN holders collect VAT and disappear before remittance.
Audits are typically conducted months or years after such activities occur, reflecting a reactive enforcement model that is resource-intensive and inefficient (GAO, 2022). The lack of a unified analytics engine capable of consolidating taxpayer activities across platforms prevents near real-time detection of inconsistencies and weakens KRA’s ability to prioritize audits based on evidence-driven risk assessment. This not only contributes to revenue loss but also undermines perceptions of fairness, as compliant SMEs may be audited while sophisticated evaders remain undetected (Muehlbacher & Kirchler, 2021).

## Objectives of the Study

### General Objective
To design and implement a prototype system that integrates and analyzes SME tax data for enhanced compliance monitoring and fraud detection.

### Specific Objectives
1.	To collect and simulate representative SME tax data (invoices, returns and payments)
2.	To implement an unsupervised anomaly detection model using the Isolation Forest algorithm to identify multi-dimensional compliance risks.
3.	To develop an Explainable AI (XAI) dashboard that supports auditor decision-making through interpretable risk indicators and SHAP-based explanations.
4.	To evaluate the performance of the proposed system using standard classification metrics, including Precision, Recall, and F1-Score.

## Justification of the Study

Enhancing tax compliance without increasing statutory tax rates is a central policy objective under Kenya’s Bottom-Up Economic Transformation Agenda (BETA), which emphasizes revenue optimization through efficiency and leakage reduction (GoK, 2023). Prior studies highlight that weak cross-system verification and delayed detection of anomalies are major contributors to SME-related revenue losses (Kariuki, 2022; OECD, 2025; IMF, 2023). However, limited academic work demonstrates practical, analytics-driven prototypes tailored to the institutional realities of developing economies.
This study is justified on four grounds. First, it contributes to the literature on DRM by demonstrating how integrated analytics can improve compliance precision in low-label environments. Second, it introduces explainability as a governance requirement, aligning with emerging concerns around algorithmic transparency, accountability, and procedural justice in public administration (Cath, 2018; Crawford, 2021). Third, it supports administrative efficiency by proposing automation mechanisms that reduce manual reconciliation workloads for auditors while minimizing unnecessary compliance burdens for SMEs (Braithwaite, 2020). Finally, the study provides a scalable and policy-relevant foundation for future collaboration with KRA and other public finance institutions.

## Scope of the Study
The scope of this study is limited to:
1.	Small and Medium Enterprises (SMEs) operating within Kenya;
2.	VAT and Income Tax compliance only;
3.	The use of synthetic data to simulate iTax declarations and eTIMS invoice records;
4.	An unsupervised anomaly detection approach without reliance on labeled fraud data;
5.	A prototype deployment environment with a single-user, auditor-facing dashboard.

> **NB:** The study deliberately employs synthetic data rather than real taxpayer records in order to ensure full compliance with the Kenya Data Protection Act, 2019 (DPA 2019) and to uphold ethical research standards.
> The Data Protection Act, 2019 classifies taxpayer information, including VAT returns, customs declarations, transaction records, and identifiers, as personal data and sensitive personal data, whose processing is subject to strict legal safeguards such as lawfulness, purpose limitation, data minimization, and confidentiality (Republic of Kenya, 2019). In particular, Sections 25 and 26 of the Act require that personal data be processed only for explicit, legitimate purposes and with appropriate authorization, safeguards, and consent.
In line with these provisions, this study does not involve live integration with KRA systems, including iTax, eTIMS, ICMS, or RECs. It also does not access real taxpayer records, customs data, or operational enforcement systems, nor does it trigger compliance actions or audits. Instead, all experimentation and system evaluation are conducted using synthetically generated datasets that statistically resemble real SME VAT transaction patterns without representing any identifiable individual or business entity.


