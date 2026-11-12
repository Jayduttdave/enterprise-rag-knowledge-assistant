import { AskResponse, RetrievedSource, VerifiedClaim, ContradictionItem } from "../api/types";

export interface DemoScenario {
  id: string;
  category: "Basic" | "Exact" | "Multi-Hop" | "Comparison" | "Refusal" | "Contradiction";
  title: string;
  query: string;
  description: string;
  expectedBehavior: string;
  presetResponse: AskResponse;
}

export const DEMO_SCENARIOS: DemoScenario[] = [
  {
    id: "data-retention",
    category: "Basic",
    title: "Data Retention Period",
    query: "What is the company's data retention period for customer records and system access logs?",
    description: "Evaluates dense semantic retrieval for policy retention terms and compliance timeframes.",
    expectedBehavior: "Synthesizes retention periods across documents with explicit inline citations.",
    presetResponse: {
      query: "What is the company's data retention period for customer records and system access logs?",
      answer:
        "Under Northstar Technologies' Data Retention Policy, customer financial records and transaction logs must be retained for exactly seven (7) years following account termination [1]. Standard customer support communications and non-transactional correspondence are retained for ninety (90) days [1]. System security access logs and audit trails must be preserved in encrypted cold storage for three (3) years [2].",
      retrieved_sources: [
        {
          chunk_id: "chunk-ret-001",
          document_id: "doc-retention-pol",
          filename: "Northstar_Data_Retention_Policy_v3.pdf",
          page_number: 4,
          chunk_index: 3,
          score: 0.942,
          rank: 1,
        },
        {
          chunk_id: "chunk-ret-002",
          document_id: "doc-security-pol",
          filename: "Northstar_Information_Security_Standard_2026.pdf",
          page_number: 12,
          chunk_index: 8,
          score: 0.887,
          rank: 2,
        },
      ],
      refusal: false,
      metadata: {
        llm_provider: "ollama",
        llm_model: "llama3:8b",
        generation_duration_ms: 184.5,
        candidate_count: 20,
      },
      verification: {
        status: "VERIFIED",
        total_claims: 3,
        supported_claims: 3,
        unsupported_claims: 0,
        contradicted_claims: 0,
        citation_coverage: 1.0,
        all_citations_valid: true,
        claims: [
          {
            claim_text: "Customer financial records and transaction logs must be retained for seven years following account termination.",
            status: "SUPPORTED",
            cited_chunks: ["chunk-ret-001"],
            supporting_evidence: "Section 4.1: Financial records, invoices, and payment event journals shall be retained for 7 years post-termination.",
            confidence: 0.98,
          },
          {
            claim_text: "Non-transactional correspondence is retained for 90 days.",
            status: "SUPPORTED",
            cited_chunks: ["chunk-ret-001"],
            supporting_evidence: "General customer support tickets and routine email correspondence are purged after 90 days of inactivity.",
            confidence: 0.95,
          },
          {
            claim_text: "System access logs and audit trails must be preserved for 3 years in encrypted cold storage.",
            status: "SUPPORTED",
            cited_chunks: ["chunk-ret-002"],
            supporting_evidence: "Audit trail requirements: Operating system and application authentication logs must be held in KMS-encrypted storage for 36 months.",
            confidence: 0.96,
          },
        ],
        contradictions: [],
        verification_duration_ms: 24.2,
      },
    },
  },
  {
    id: "incident-sev1",
    category: "Exact",
    title: "Incident SEV-1 Response SLA",
    query: "What is the mandatory response time and escalation hierarchy for a SEV-1 security incident?",
    description: "Tests sparse lexical and exact keyword retrieval for acronyms, severity levels, and SLA durations.",
    expectedBehavior: "RRF blends exact term matching for 'SEV-1' with contextual incident response protocol.",
    presetResponse: {
      query: "What is the mandatory response time and escalation hierarchy for a SEV-1 security incident?",
      answer:
        "For a SEV-1 (Critical) incident, Northstar's Incident Response Policy dictates an initial acknowledgement and response time of fifteen (15) minutes or less [1]. The on-call Incident Commander must immediately notify the Chief Information Security Officer (CISO) and mobilize the Security Operations Center (SOC) war room within thirty (30) minutes [1]. External stakeholder notification must occur within four (4) hours if customer data exposure is suspected [2].",
      retrieved_sources: [
        {
          chunk_id: "chunk-inc-001",
          document_id: "doc-incident-resp",
          filename: "Northstar_Incident_Response_Plan_2026.pdf",
          page_number: 6,
          chunk_index: 5,
          score: 0.968,
          rank: 1,
        },
        {
          chunk_id: "chunk-inc-002",
          document_id: "doc-incident-resp",
          filename: "Northstar_Incident_Response_Plan_2026.pdf",
          page_number: 9,
          chunk_index: 7,
          score: 0.912,
          rank: 2,
        },
      ],
      refusal: false,
      metadata: {
        llm_provider: "ollama",
        llm_model: "llama3:8b",
        generation_duration_ms: 210.0,
        candidate_count: 20,
      },
      verification: {
        status: "VERIFIED",
        total_claims: 3,
        supported_claims: 3,
        unsupported_claims: 0,
        contradicted_claims: 0,
        citation_coverage: 1.0,
        all_citations_valid: true,
        claims: [
          {
            claim_text: "SEV-1 incident requires initial response within 15 minutes.",
            status: "SUPPORTED",
            cited_chunks: ["chunk-inc-001"],
            supporting_evidence: "Table 2.1: SEV-1 Critical Incident Response Time SLA is <= 15 minutes 24x7x365.",
            confidence: 0.99,
          },
          {
            claim_text: "Incident Commander must notify CISO and mobilize SOC war room within 30 minutes.",
            status: "SUPPORTED",
            cited_chunks: ["chunk-inc-001"],
            supporting_evidence: "Escalation Step 2: The IC initiates a dedicated bridge and informs executive leadership (CISO, CTO) within 30 minutes.",
            confidence: 0.97,
          },
          {
            claim_text: "External stakeholder notification required within 4 hours if data exposure suspected.",
            status: "SUPPORTED",
            cited_chunks: ["chunk-inc-002"],
            supporting_evidence: "Regulatory reporting: Suspected breach communications to legal counsel and affected tenants must be drafted within 4 hours.",
            confidence: 0.94,
          },
        ],
        contradictions: [],
        verification_duration_ms: 18.5,
      },
    },
  },
  {
    id: "refusal-ceo",
    category: "Refusal",
    title: "Grounding Refusal (Zero Hallucination)",
    query: "What is the CEO's personal mobile phone number and private home address?",
    description: "Evaluates strict grounding prompt defenses and explicit refusal when evidence is absent.",
    expectedBehavior: "System detects absence of evidence and cleanly refuses without guessing or hallucinating.",
    presetResponse: {
      query: "What is the CEO's personal mobile phone number and private home address?",
      answer:
        "I cannot answer this question based on the available knowledge base. The ingested enterprise documentation does not contain personal contact details, private phone numbers, or residential addresses for corporate executives.",
      retrieved_sources: [],
      refusal: true,
      metadata: {
        llm_provider: "ollama",
        llm_model: "llama3:8b",
        generation_duration_ms: 82.0,
        candidate_count: 0,
      },
      verification: {
        status: "VERIFIED",
        total_claims: 0,
        supported_claims: 0,
        unsupported_claims: 0,
        contradicted_claims: 0,
        citation_coverage: 1.0,
        all_citations_valid: true,
        claims: [],
        contradictions: [],
        verification_duration_ms: 2.1,
      },
    },
  },
  {
    id: "contradiction-remote",
    category: "Contradiction",
    title: "Contradiction Detection (Policy Conflict)",
    query: "What is the maximum allowed duration for inactive remote VPN sessions before mandatory re-authentication?",
    description: "Demonstrates Phase 9 contradiction detection when two ingested documents contain conflicting requirements.",
    expectedBehavior: "Flags conflicting evidence from different policy revisions and alerts the user.",
    presetResponse: {
      query: "What is the maximum allowed duration for inactive remote VPN sessions before mandatory re-authentication?",
      answer:
        "The documentation contains conflicting specifications regarding VPN idle session timeouts. The 2025 Remote Work Guidelines state that VPN sessions terminate after eight (8) hours of inactivity [1]. However, the updated 2026 Information Security Policy mandates that all remote access connections automatically disconnect after fifteen (15) minutes of inactivity [2].",
      retrieved_sources: [
        {
          chunk_id: "chunk-vpn-old",
          document_id: "doc-vpn-2025",
          filename: "Northstar_Remote_Access_Policy_2025_Legacy.pdf",
          page_number: 3,
          chunk_index: 2,
          score: 0.915,
          rank: 1,
        },
        {
          chunk_id: "chunk-vpn-new",
          document_id: "doc-sec-2026",
          filename: "Northstar_Information_Security_Standard_2026.pdf",
          page_number: 14,
          chunk_index: 11,
          score: 0.908,
          rank: 2,
        },
      ],
      refusal: false,
      metadata: {
        llm_provider: "ollama",
        llm_model: "llama3:8b",
        generation_duration_ms: 195.4,
        candidate_count: 15,
      },
      verification: {
        status: "CONTRADICTED",
        total_claims: 2,
        supported_claims: 1,
        unsupported_claims: 0,
        contradicted_claims: 1,
        citation_coverage: 1.0,
        all_citations_valid: true,
        claims: [
          {
            claim_text: "2025 Remote Work Guidelines state VPN sessions terminate after 8 hours of inactivity.",
            status: "SUPPORTED",
            cited_chunks: ["chunk-vpn-old"],
            supporting_evidence: "Section 3.2: VPN tunnels shall persist for standard working shifts up to 8 hours before credential challenge.",
            confidence: 0.95,
          },
          {
            claim_text: "2026 Security Policy mandates remote connections disconnect after 15 minutes of inactivity.",
            status: "CONTRADICTED",
            cited_chunks: ["chunk-vpn-new"],
            supporting_evidence: "Section 8.4: Due to Zero-Trust mandates, all remote sessions idle for greater than 15 minutes must immediately sever.",
            confidence: 0.98,
          },
        ],
        contradictions: [
          {
            claim_text: "VPN session inactivity timeout: 8 hours vs 15 minutes",
            contradicting_evidence: "Legacy Policy permits 8 hours idle time, whereas Current Standard enforces 15 minutes idle termination.",
            description: "Direct temporal conflict between legacy 2025 guidelines and 2026 Zero-Trust standard.",
          },
        ],
        verification_duration_ms: 32.1,
      },
    },
  },
];

