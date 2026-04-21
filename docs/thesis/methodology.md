# METHODOLOGY
## Chapter Introduction
This chapter presents the methodological framework employed in the development and evaluation of Tax360, an AI-enabled compliance analytics framework for VAT enforcement in Kenya. The research follows a Design Science Research (DSR) paradigm, which emphasizes the construction and evaluation of artifacts to solve real-world organizational problems while generating design knowledge (Hevner et al., 2004). The methodology details: (i) requirement specification and fact-finding, (ii) system analysis of the current tax administration environment, (iii) design and development of the proposed system, (iv) implementation, (v) testing and evaluation, and (vi) deployment strategy.

## Research Design and Methodological Approach
The study follows the Design Science Research (DSR) paradigm (Hevner et al., 2004), appropriate for developing Tax360 as a real-world artifact addressing SME VAT compliance. DSR focuses on building and evaluating artifacts that provide both practical utility and design knowledge. The research iteratively follows six stages:
	Problem Diagnosis: Identifying fragmentation between KRA systems (iTax and eTIMS), reconciliation gaps, and governance risks.
	Design: Specifying system architecture, risk scoring engine, feature set, and explainability requirements.
	Implementation: Developing a prototype combining unsupervised machine learning, deterministic fiscal rules, and network analytics.
	Demonstration: Running the system on synthetic datasets to simulate SME VAT transactions.
	Evaluation: Measuring detection performance using precision, recall, F1-score, and AUC-ROC, and assessing explainability outputs for governance alignment.
	Communication: Documenting methodology, results, and insights for replicability and knowledge transfer.
The iterative DSR cycle ensures continuous refinement, integrating technical feasibility with public-sector governance principles such as transparency, accountability, and legitimacy.

## Model Overview
Tax360 conceptualizes compliance outcomes as shaped by three interacting mechanisms. The deterrence pathway posits that improved detection precision increases perceived audit probability and the expected cost of evasion (Allingham & Sandmo, 1972; Slemrod, 2019). The legitimacy pathway posits that explainable, evidence-based enforcement improves perceptions of fairness and institutional legitimacy, strengthening voluntary compliance (Frey & Kirchler, 2022). The burden pathway posits that automation and guidance reduce compliance friction, directly improving compliance intent and moderating the impact of fairness on compliance by making compliance practically achievable (Braithwaite, 2020; Ribeiro & Lopes, 2022). This integrated view aligns with the idea that enforcement power and trust can be mutually reinforcing under conditions of procedural justice (Kirchler et al., 2008). 

## Hypothesis
H1: Higher perceived detection risk from anomaly modeling positively influences voluntary compliance intent. 
H2: Explainable audit flags enhance perceptions of fairness in tax governance. 
H3: Fairness positively influences voluntary compliance intent. 
H4: Reduced compliance burden increases voluntary compliance intent. 
H5: Perceived burden reduction moderates the relationship between fairness and compliance intent. 
H6: The combined effect of detection risk, fairness, and burden reduction yields higher compliance outcomes than any individual pathway alone. 
![Digital Tranformation of Tax Administration](docs/digitaltransformation.jpg)
![Forum on Tax Administration](docs/taxadminforum.jpg)

## Data Collection Methods
### Interviews
Purpose: Understand operational workflows, audit priorities, pain points, and governance considerations in KRA VAT compliance.
Participants: 10–15 KRA tax auditors and compliance officers, purposively selected based on direct experience with iTax and eTIMS.
Method: Semi-structured interviews with open-ended questions. Each session lasted 30–45 minutes, recorded (with consent) and transcribed for thematic analysis.
Sampling: Purposive sampling ensures inclusion of participants with direct knowledge of system workflows and enforcement practices.

### Questionnaires
Purpose: Gather SME perspectives on compliance burden, system adoption, and perceived fairness.
Participants: 50–100 SMEs stratified by sector (retail, wholesale, services, manufacturing) and turnover band (low, medium, high).
Method: Mix of Likert-scale and multiple-choice questions. Distributed electronically or in person.
Sampling: Stratified random sampling ensures representation across sectors and turnover bands.

### Ethical Considerations
Informed Consent: All participants briefed about study purpose, voluntary participation, and confidentiality.
Confidentiality: Participant data anonymized; SME identifiers replaced with pseudonyms.
Ethical Approval: Approval obtained from the university ethics committee prior to data collection.
Data Protection: Compliance with Kenya Data Protection Act (2019); encrypted storage and restricted access.

## Data Simulation Methodology
Access to real taxpayer datasets is often restricted due to legal, ethical, and political risks, and using such data in research can expose SMEs to harm. Synthetic data provides a privacy-preserving alternative when engineered carefully to reflect plausible distributions and relationships (De Souza & Ribeiro, 2021). Tax360 constructed a synthetic dataset comprising 10,000 SME profiles and 200,000 VAT invoice records. SME profiles included sector, turnover band, filing frequency, and historical compliance proxies (e.g., filing timeliness and frequency of Nil declarations). Invoice records included transaction timestamps, VAT values, and counterparty identifiers to support network analytics. Fraud patterns were injected using rules designed to mirror common schemes: under-declaration (invoices exceed returns), ghost invoicing (input VAT spikes without plausible output), and missing trader structures (clusters with unusual counterparty centrality and circular flows). Because injected fraud points are known, evaluation can compute precision, recall, and AUC-ROC with clear ground truth labels for anomaly cases. 
	SME Profiles: 10,000 entities, including sector, turnover, filing frequency, and historical compliance proxies (timeliness, nil filings).
	VAT Invoices: 200,000 records with transaction dates, VAT values, and counterparty IDs.
	Fraud Pattern Injection: Mimicked common schemes:
	Under-declaration: invoices exceed declared sales.
	Ghost invoicing: input VAT spikes without plausible output.
	Missing trader structures: clusters with unusual counterparty centrality and circular flows.

## Methodology for System Analysis
### Tax360 Framework
 ![Tax360 Framework](docs/tax360framework.jpg)
The above Tax360 Framework visualizes an integrated pipeline that transforms fragmented data into actionable, accountable tax intelligence. The following is a short description of its core components: 
Data Integration Layer: The process begins by reconciling two parallel information silos: 
iTax (self-declarations) and eTIMS (real-time invoices). 
Tax360 Analytics Engine: This hybrid core utilizes three distinct analytical methods: 
Unsupervised Anomaly Detection: Uses Isolation Forest to identify outliers without needing historical labels. 
Transaction-Network Indicators: Maps relationships between entities to detect coordinated fraud, such as "missing trader" schemes. 
Explainable AI (SHAP-based XAI): Breaks down complex risk scores into understandable drivers for human review. 
Governance & Auditor Dashboard: The output provides auditors with a Composite Risk Score and a SHAP Waterfall Plot that lists specific drivers—such as high invoice variance or strategic filing lags—ensuring "human-in-the-loop" accountability. 
Behavioral Outcomes: By moving from batch audits to precise, explainable targeting, the framework seeks a synergy between deterrence power and institutional trust, ultimately fostering higher voluntary compliance. 

### Tax360 Data Flow
 ![Tax360 Data Flow](docs/dataflow.jpg)
The Tax360 data flow above represents an integrated pipeline that transforms raw, siloed tax data into actionable compliance intelligence through the following stages: 
	Data Ingestion and Harmonization: The framework ingest parallel data streams from iTax (periodic summary-level declarations) and eTIMS (near-real-time invoice transactions). This layer harmonizes schemas and validates records to prepare them for reconciliation. 
	Reconciliation and Feature Engineering: The system performs automated reconciliation to identify discrepancies, the "silo effect", between point-of-sale invoices and self-declared returns. It computes critical features such as invoice variance, filing lag, and network exposure. 
	Hybrid Analytics and Risk Scoring: Reconciled data is processed by a hybrid engine combining an unsupervised anomaly detector (Isolation Forest), a deterministic fiscal rule layer, and a network risk component. These inputs are fused into a Composite Risk Score (CRS) used to rank SME profiles. 
	Explainable Visualization and Workflow: The final intelligence is delivered to an auditor dashboard. This interface provides ranked queues and SHAP-based local explanations, allowing auditors to view the specific drivers of a risk flag (e.g., high invoice-return gaps) and choose appropriate interventions, such as discrepancy notifications or full audits  


### Context Diagram
![Context Diagram](docs/contextdiagram.png)

### Data Flow Diagrams

![Level 1 Data Flow Diagram](docs/level1dataflow.png) 
Level 1 Data Flow Diagram

![Level 2 Data Flow Diagram](docs/level2dataflow.png) 
Level 2 Data Flow Diagram

 
### Database Normalization
Relational database normalized to 3rd Normal Form (3NF) for data integrity and minimal redundancy.

## Methodology for System Design
The proposed system design includes user interface, backend logic, and database structure.

### User Interface Design (UI/UX)
Figma was used for the prototyping process
[Can be viewed here](https://www.figma.com/design/hCP5e9YK6w4QyQz95fSFxD/Untitled?node-id=0-1&p=f&t=5QUY5ohUHHZZ2dCu-0)

The Tax360 framework above generates several key reports and dashboard views to provide actionable insights for tax auditors and administrators: 
	Governance and Auditor Dashboard Reports 
The primary interface for insight generation is the Auditor Dashboard, which includes the following components: 
	Global Risk Map: Visualizes SME risk density across different economic sectors and geographic regions. 
	Entity Profile View: Provides a comprehensive look at a specific SME, displaying its historical compliance indicators alongside its current Composite Risk Score (CRS). 
	Ranked Risk Queues: A prioritized list of SMEs ranked by their risk scores, allowing administrators to manage audit workloads efficiently. 
	Evidence Summaries: Direct links to underlying transaction records (invoices and declarations) that support the identified anomalies. 
	Analytical and Explainability Insights 
These reports break down the "why" behind a risk flag to ensure algorithmic accountability: 
	SHAP Waterfall Plots: Generates local feature attributions that explain exactly how specific behaviors (e.g., invoice variance or filing lags) contributed to an entity's risk score. 
	Ranked Feature Contributions: A list for each flagged SME showing which features had the most significant impact on its risk profile. 
	Network Centrality Reports: Identifies relational risk by highlighting entities that serve as central nodes in suspicious transaction clusters or circular flows. 
	Operational and Intervention Outputs 
The framework translates analytical insights into specific intervention reports: 
	Discrepancy Notifications: Automated reports for mid-risk cases that detail variances and invite voluntary correction from the taxpayer. 
	Audit Referral Briefs: Detailed dossiers for high-risk cases that include the risk score, evidence links, network context, and SHAP explanations for formal audit proceedings. 
	Audit Trails: A comprehensive log of all human interactions with AI-generated flags, supporting internal governance and external defensibility of enforcement decisions. 

### Entity-Relationship Diagram (ERD)
#### Key Entities
Taxpayers – represents registered SME taxpayers (core entity).
TaxReturns – stores submitted tax return records for each taxpayer.
Invoices – contains invoice data issued by taxpayers.
RiskScores – records compliance and fraud risk evaluations for taxpayers, returns, and invoices.
KRA_Admin – represents system administrators or compliance officers reviewing risk data.
AuditLogs – keeps track of all taxpayer actions and system activities for transparency and traceability.

 ![ERD for Tax360 Database](docs/erd.png)
ERD for Tax360 Database

#### Relationships
##### One-to-Many (1 → ∞)
	Taxpayers → TaxReturns — one taxpayer can file many tax returns.
	Taxpayers → Invoices — one taxpayer can issue many invoices.
	Taxpayers → RiskScores — one taxpayer can have many risk scores.
	TaxReturns → RiskScores — one tax return can be evaluated for many risk scores.
	Invoices → RiskScores — one invoice can be evaluated for many risk scores.
	KRA_Admin → RiskScores — one admin can review many risk scores.
	Taxpayers → AuditLogs — one taxpayer can generate many audit logs.

##### Many-to-Many (∞ ↔ ∞)
RiskScores acts as a linking entity between multiple entities (Taxpayers, Invoices, TaxReturns), making it a bridge for many-to-many relationships.

### Tools and Technology
**Backend:** FastAPI (Python)
**Frontend:** ReactJS + Tailwind CSS
**Database:** PostgreSQL
**Analytics:** Scikit-learn (Isolation Forest), Pandas
**State Management:** React Query


## System Implementation Methodology
### Model Selection Logic
The selection of anomaly detection techniques was guided by data availability, explainability requirements, and operational constraints typical of tax administrations in emerging economies. Supervised classification models were considered but deemed unsuitable due to the absence of reliable labeled datasets and the risk of embedding historical enforcement bias. Deep learning approaches such as autoencoders were also evaluated; however, their limited interpretability and higher computational complexity reduce their suitability for audit-facing applications.
Rule-based systems, while transparent, are insufficient as standalone mechanisms because they cannot capture novel or evolving non-compliance behaviors. Isolation Forest was therefore selected as the primary anomaly detection technique due to its ability to identify rare deviations in high-dimensional data, its scalability to large transaction volumes, and its compatibility with post-hoc explainability methods.

### Backend Implementation
Modules: Data ingestion & validation, hybrid risk engine, asynchronous API layer.
Hybrid Risk Engine: Combines:
Rule-Based Checks: Deterministic compliance rules.
Isolation Forest Anomaly Detection (Liu et al., 2008)
Network Analytics: Counterparty clustering and centrality measures.
Isolation Forest Formula:

s(x,n)= 2^{-\frac{E[h(x)]}{c(n)}} 

Where E[h(x)] = expected path length, c(n)   = average path length for n points.
Composite Risk Score:
CRS = w_1⋅V_{\text{var}} + w_2⋅I_{\text{dev}} + w_3⋅ML_{\text{anom}} + w_4⋅N_{\text{risk}} 

Weights w1-w4 tuned for operational balance.


### Risk Scoring and Decision Logic
The composite risk score generated by the system represents a probabilistic prioritization signal rather than a deterministic compliance verdict. A higher score indicates that a taxpayer exhibits multiple deviation patterns relative to peers, historical behavior, or regulatory expectations, but it does not constitute evidence of intentional non-compliance.
To preserve procedural fairness, the system is explicitly designed as a decision-support tool, whereby automated outputs are subject to human review before any enforcement action is considered. Each risk score is accompanied by feature-level contributions derived from explainable AI techniques, allowing auditors to understand which factors—such as VAT variance, invoice inconsistency rates, or network exposure—most strongly influenced the result.
This layered decision logic ensures that algorithmic outputs enhance, rather than replace, professional judgment, consistent with public-sector accountability principles.

### Frontend Implementation
The user interface is designed as a "Triage Center" for KRA officers, focusing on data density and clarity:
	Dashboard Components: Includes KPI "Heat Cards" for total revenue at risk, a Doughnut Chart for population risk distribution, and a prioritized risk queue table.
	SME 360 View: A detailed profile screen featuring an Audit Evidence module that reconciles eTIMS sales against iTax declarations side-by-side.
	Interactive Visualizations: Implementation of Recharts for trend analysis and a Force-Directed Graph to visualize trading partner networks and potential "Circular Fraud".

### Access Control and Security
Tax360 implements Role-Based Access Control (RBAC) to ensure data confidentiality:
	Permissions: Three levels are defined: Admin (System management), Compliance Officer (Audit actions), and Auditor (Read-only reports).
	Enforcement: Access is enforced at the API level via JWT claims and on the client-side using React Route Guards, preventing unauthorized access to sensitive tax records.

 
Figure 9 System Architecture
3.7 System Testing Methodology
3.7.1 Unit Testing
During unit testing, individual modules such as data parsers, validation scripts, and scoring algorithms are tested independently to verify that they produce accurate and consistent outputs. With a focus on verifying logic correctness, handling of missing or invalid data, and adherence to expected data formats. Python’s unittest or pytest frameworks are utilized to automate these checks and ensure reproducibility.

3.7.2 Integration Testing
Conducted to assess the interaction between backend services, the database, and the frontend interface. This phase ensures that data flows correctly from the ingestion module into the database, is processed by the analytics engine, and displayed accurately on the dashboard. Integration testing also validates API endpoints, ensuring that requests from the frontend return the correct responses, and that updates in the backend reflect in near real-time on the user interface. Tools such as Postman or manual API tests can be employed to verify data integrity during this phase.

3.7.3 System Testing
Evaluates the prototype as a whole, simulating end-to-end scenarios that a compliance officer would encounter. Synthetic datasets representing SME invoices, returns, and payments are used to mimic real-world conditions, allowing the system to flag anomalies, generate risk scores, and present actionable insights on the dashboard. Scenario-based testing ensures that both normal and fraudulent patterns are correctly identified, that alerts trigger as expected, and that edge cases—such as duplicate invoices, missing returns, or extreme outlier transactions—are handled gracefully.

3.7.4 User Acceptance Testing
Selected users, such as accounting students or simulated compliance officers, interact with the dashboard to validate usability, intuitiveness, and accuracy of risk presentation. Feedback collected during UAT informs minor adjustments to the interface, improves filter functionality, and ensures that the system meets the intended objectives of cross-verifying SME tax data, identifying potential non-compliance, and supporting decision-making.

3.7.5 Testing Techniques
Functional Testing: Check that all features (risk scoring, alerts, visualization) work as intended.
Boundary Testing: Input extreme values for invoices, returns, and payments to ensure stability.
Scenario Testing: Use realistic SME tax scenarios to simulate fraud or VAT under-declaration.
Regression Testing: Ensure new rule additions or module changes do not break existing functionality.
Performance Testing: Evaluate dashboard response time for 100 simulated SMEs.

3.8 Evaluation 
3.8.1 Interpretation of Evaluation Metrics
Performance metrics reported in this study must be interpreted within the context of synthetic data generation and simulated anomaly labels. Precision, recall, and AUC-ROC scores therefore reflect the system’s ability to recover injected risk patterns rather than confirmed instances of tax fraud. This evaluation approach is appropriate for validating the internal logic, sensitivity, and robustness of the risk engine at the prototyping stage.
Importantly, the system’s effectiveness is not measured by its capacity to “detect fraud,” but by its ability to meaningfully reduce the audit search space and improve risk differentiation among SMEs. In operational settings, such systems are typically validated through shadow testing against historical audit outcomes, a step recommended for future deployment once legal and institutional approvals are obtained.

3.8.2 Evaluation Design
Technical evaluation compared Tax360 with unsupervised baselines commonly used for anomaly detection: LOF and One-Class SVM. Metrics reported include precision, recall, F1-score, and AUC-ROC. The evaluation emphasized precision because false positives have outsized legitimacy and burden costs in SME contexts, and because high false positive rates can undermine the adoption of analytics by auditors who lose trust in the system (Muehlbacher & Kirchler, 2021). The evaluation also considered governance-oriented criteria: whether explanations were coherent, traceable to evidence, and usable in an audit workflow. Because the dataset is synthetic, the evaluation is a feasibility demonstration rather than a definitive claim of real-world effectiveness; future field validation is required.

While the conceptual framework articulates behavioral and institutional hypotheses (H1–H6), the current study evaluates only the technical feasibility, analytical validity, and governance alignment of the proposed compliance analytics system. Due to the absence of live deployment, real taxpayer interaction, and operational enforcement authority, behavioral outcomes such as perceived fairness, deterrence response, and burden reduction are not empirically tested in this phase.
Instead, the hypotheses serve as a theoretical foundation guiding system design choices, particularly the emphasis on explainability, proportionality, and decision-support rather than automated enforcement. These hypotheses are intended for future empirical validation through pilot deployments, survey instruments, and quasi-experimental designs once the system is operationally embedded within a tax administration context.
 

3.9 Methodological Assumptions and Constraints
3.9.1 Scope Delimitation: The Exclusion of iCMS and RECTS
Although ICMS and RECTS are integral to Kenya’s revenue and trade enforcement framework, their integration was deliberately excluded from the Tax360 prototype due to legal, ethical, and practical constraints. Customs and cargo-tracking datasets contain highly sensitive commercial, security, and cross-border information, access to which is governed by strict statutory controls under the East African Community Customs Management Act and the Kenya Data Protection Act, 2019.
From a system design perspective, Tax360 is architected to support future ingestion of customs-related indicators—such as declared import values, HS codes, transit anomalies, and cargo dwell times—as additional risk features. Their exclusion at this stage reflects a phased and realistic implementation strategy rather than a design limitation, aligning the prototype with the operational realities of public-sector system deployment.

This study operates under several methodological constraints that are explicitly acknowledged to ensure analytical transparency and academic rigor. First, the absence of access to live Kenya Revenue Authority (KRA) systems and historical audit outcomes necessitates the use of synthetic data rather than real taxpayer records. Consequently, the proposed system does not seek to predict confirmed tax evasion but instead focuses on identifying anomalous compliance patterns for audit prioritization.
Second, the anomaly detection approach relies on unsupervised machine learning due to the lack of labeled enforcement data, a condition commonly observed in public-sector tax environments. While this limits the ability to measure true positive enforcement outcomes, it aligns with the practical realities of early-stage risk triage systems, where the objective is to rank cases by relative risk rather than to make definitive compliance judgments.
Third, system integration is modeled under the assumption of consistent taxpayer identifiers across platforms (iTax, eTIMS, ICMS, and RECTs). In practice, data quality issues such as missing records, delayed reporting, and reconciliation inconsistencies may affect model inputs. To mitigate this, the proposed architecture incorporates null-tolerant feature engineering and confidence thresholds to prevent risk inflation due to incomplete data.


3.10 System Deployment Methodology
3.10.1 Deployment Approach
For a prototype:
	Pilot deployment on a local server environment using FastAPI and PostgreSQL.
	Phase-wise rollout:
	Phase 1: Backend data processing and risk scoring module
	Phase 2: Frontend dashboard with high-risk SME queue and evidence view
	Phase 3: Optional model retraining and explainability interface
Parallel or direct deployment is unnecessary for a prototype due to absence of live KRA systems.

 
3.10.2 Baseline Configuration, Tuning, and Practical Deployment Constraints 
Baseline configuration matters in anomaly detection because parameter choices can significantly alter the false-positive rate. For LOF, we explored neighborhood sizes representing small, medium, and large local neighborhoods (k values tuned across a grid) and selected the configuration that maximized F1-score while constraining precision to a policy-relevant minimum. For One-Class SVM, we tuned kernel type and nu (an upper bound on training errors and a lower bound on support vectors), again prioritizing precision because false positives are costly in SME contexts. These tuning practices mirror operational realities: tax administrations rarely accept black-box tuning that produces high alert volumes without clear gains, because auditors have limited capacity and because high false-positive rates undermine institutional legitimacy and auditor trust in the tool (Muehlbacher & Kirchler, 2021; Janssen et al., 2020). 
In addition to statistical tuning, Tax360 considered practical deployment constraints. First, data pipelines must cope with incomplete or delayed records. SMEs may upload invoices late, misclassify transactions, or experience connectivity issues. Second, sector heterogeneity implies that a single global threshold can be unfair. For example, seasonal businesses may exhibit high variance during peak periods without evasion intent. Third, audit capacity constraints require that scores be convertible into a manageable queue size. Tax360 therefore supports configurable risk thresholds per sector and turnover band, and it exposes ranking rather than binary decisions to allow administrators to manage workload while preserving transparency. 
Finally, because public-sector analytics systems are subject to scrutiny, reproducibility and traceability were treated as design requirements. Every score is generated from versioned model parameters, logged feature values, and time-stamped ingestion records. This practice supports accountability and internal governance review and aligns with broader AI oversight expectations and management-system thinking (ISO, 2022; Misuraca & van Noordt, 2020). 

3.10.3 Behavioral Evaluation Plan for Field Pilots 
The current study evaluates technical feasibility using synthetic data. In an operational pilot, a complementary behavioral evaluation would be necessary to test the conceptual model’s legitimacy and burden pathways. A practical design would combine (a) a stepped-wedge rollout across regions or sectors, (b) survey measures capturing perceived fairness, trust, and burden, and (c) administrative outcomes such as filing timeliness, variance reductions, and voluntary corrections. Such designs help isolate whether explainable discrepancy notifications produce behavior change beyond enforcement intensity. They also help detect unintended harms, such as SMEs disengaging from formal systems due to perceived surveillance or confusion, which would be counterproductive. This pilot logic is consistent with public-sector AI adoption research emphasizing the need to evaluate not only accuracy but also public value, legitimacy, and organizational fit (Sun & Medaglia, 2019; Wirtz & Müller, 2019). 
