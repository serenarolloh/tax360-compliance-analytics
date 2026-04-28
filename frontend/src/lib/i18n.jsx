import { createContext, useContext, useState } from 'react'

const STRINGS = {
  en: {
    // Nav
    dashboard:        'Dashboard',
    taxpayers:        'Taxpayers',
    riskScores:       'Risk Scores',
    compliance:       'Compliance',
    analytics:        'Analytics',
    reports:          'Reports',
    settings:         'Settings',
    auditTrail:       'Audit Trail',
    network:          'Network',
    // Dashboard
    triageCenter:     'Triage Center',
    triageSub:        'KRA Auditor Command — Prioritised risk workload',
    refresh:          'Refresh',
    revenueAtRisk:    'Revenue at Risk',
    criticalHighFlags:'From CRITICAL & HIGH flags',
    flaggedEntities:  'Flagged Entities',
    ofPortfolio:      'of portfolio',
    complianceRate:   'Compliance Rate',
    filingCompliance: 'Filing & payment compliance',
    avgRiskScore:     'Avg CRS Score',
    compositeRiskScore:'Composite Risk Score (0–100)',
    populationRisk:   'Population Risk Distribution',
    entitiesScored:   'entities scored',
    live:             'Live',
    globalRiskMap:    'Global Risk Map',
    riskMapSub:       'ML risk density by sector × region',
    fullAnalytics:    'Full analytics',
    rankedRiskQueue:  'Ranked Risk Queue',
    rankedRiskQueueSub:'Priority audit workload · Sorted by CRS · Click to open 360° view',
    viewAll:          'View all',
    noHighRisk:       'No high-risk taxpayers found',
    // Profile
    sme360:           'SME 360° View',
    overview:         'Overview',
    compliance_tab:   'Compliance',
    evidence:         'Audit Evidence',
    explainability:   'Explainability',
    activity:         'Activity',
    riskDetail:       'Risk Detail',
    etimsVsItax:      'eTIMS vs iTax Reconciliation',
    etimsVsItaxSub:   'Invoice records (eTIMS) reconciled against iTax declarations',
    etimsColumn:      'eTIMS Invoice',
    itaxColumn:       'iTax Declared',
    varianceColumn:   'Variance',
    statusColumn:     'Status',
    shapWaterfall:    'SHAP Feature Attributions',
    shapSub:          'How each behaviour contributed to the Composite Risk Score',
    rankedFeatures:   'Ranked Feature Contributions',
    baselineAvg:      'Baseline (avg population)',
    finalScore:       'Final ML Score',
    interventionTier: 'Recommended Intervention',
    primaryDriver:    'Primary Risk Driver',
    // Audit Trail
    auditTrailSub:    'Complete log of scoring events and compliance flag activity',
    // Network
    networkSub:       'Trading partner network · Suspicious clusters · Circular fraud detection',
    circularRisk:     'Circular Flow Risk',
    centralityScore:  'Network Centrality',
    sharedViolations: 'Shared Violations',
    // Common
    loading:          'Loading…',
    error:            'Error loading data',
    noData:           'No data available',
    generate:         'Generate',
    export:           'Export CSV',
    close:            'Close',
  },
  sw: {
    // Nav
    dashboard:        'Dashibodi',
    taxpayers:        'Walipa Kodi',
    riskScores:       'Alama za Hatari',
    compliance:       'Uzingatifu',
    analytics:        'Uchambuzi',
    reports:          'Ripoti',
    settings:         'Mipangilio',
    auditTrail:       'Rekodi ya Ukaguzi',
    network:          'Mtandao',
    // Dashboard
    triageCenter:     'Kituo cha Tathmini',
    triageSub:        'Amri ya Wakaguzi KRA — Orodha ya kazi yenye kipaumbele',
    refresh:          'Sasisha',
    revenueAtRisk:    'Mapato Yako Hatarini',
    criticalHighFlags:'Kutoka kwa alama HATARI & JUU',
    flaggedEntities:  'Waliopewa Alama',
    ofPortfolio:      'ya mfuko',
    complianceRate:   'Kiwango cha Uzingatifu',
    filingCompliance: 'Uzingatifu wa faili na malipo',
    avgRiskScore:     'Wastani wa CRS',
    compositeRiskScore:'Alama ya Hatari ya Pamoja (0–100)',
    populationRisk:   'Usambazaji wa Hatari ya Idadi ya Watu',
    entitiesScored:   'waliohesabiwa',
    live:             'Moja kwa Moja',
    globalRiskMap:    'Ramani ya Hatari ya Kimataifa',
    riskMapSub:       'Msongamano wa hatari kwa sekta × mkoa',
    fullAnalytics:    'Uchambuzi kamili',
    rankedRiskQueue:  'Orodha ya Hatari kwa Kipaumbele',
    rankedRiskQueueSub:'Mzigo wa ukaguzi wenye kipaumbele · Piga ili ufungue mtazamo wa 360°',
    viewAll:          'Tazama Zote',
    noHighRisk:       'Hakuna walipa kodi wa hatari ya juu',
    // Profile
    sme360:           'Mtazamo wa SME 360°',
    overview:         'Muhtasari',
    compliance_tab:   'Uzingatifu',
    evidence:         'Ushahidi wa Ukaguzi',
    explainability:   'Maelezo',
    activity:         'Shughuli',
    riskDetail:       'Maelezo ya Hatari',
    etimsVsItax:      'Upatanisho wa eTIMS dhidi ya iTax',
    etimsVsItaxSub:   'Rekodi za ankara (eTIMS) zilizopatiwa na matamko ya iTax',
    etimsColumn:      'eTIMS (Ankara)',
    itaxColumn:       'iTax (Tamko)',
    varianceColumn:   'Tofauti',
    statusColumn:     'Hali',
    shapWaterfall:    'Sababu za Kipengele cha SHAP',
    shapSub:          'Jinsi tabia kila moja ilivyochangia Alama ya Hatari ya Pamoja',
    rankedFeatures:   'Vipengele Vilivyopangwa kwa Mchango',
    baselineAvg:      'Msingi (wastani wa idadi ya watu)',
    finalScore:       'Alama ya Mwisho ya ML',
    interventionTier: 'Ngazi Inayopendekezwa ya Uingiliaji',
    primaryDriver:    'Kiendeshaji Kikuu cha Hatari',
    // Audit Trail
    auditTrailSub:    'Rekodi kamili ya matukio ya alama na shughuli za uzingatifu',
    // Network
    networkSub:       'Mtandao wa washirika wa biashara · Vikundi vya shaka · Ugunduzi wa udanganyifu wa mviringo',
    circularRisk:     'Hatari ya Mtiririko wa Mviringo',
    centralityScore:  'Ukati wa Mtandao',
    sharedViolations: 'Ukiukaji Ulishirikishwa',
    // Common
    loading:          'Inapakia…',
    error:            'Hitilafu kupakia data',
    noData:           'Hakuna data inayopatikana',
    generate:         'Tengeneza',
    export:           'Hamisha CSV',
    close:            'Funga',
  },
}

const I18nContext = createContext({ lang: 'en', setLang: () => {}, t: k => k })

export function I18nProvider({ children }) {
  const [lang, setLang] = useState(() => localStorage.getItem('tax360_lang') || 'en')

  function setLanguage(l) {
    setLang(l)
    localStorage.setItem('tax360_lang', l)
  }

  function t(key) {
    return STRINGS[lang]?.[key] ?? STRINGS.en[key] ?? key
  }

  return (
    <I18nContext.Provider value={{ lang, setLang: setLanguage, t }}>
      {children}
    </I18nContext.Provider>
  )
}

export function useI18n() {
  return useContext(I18nContext)
}
