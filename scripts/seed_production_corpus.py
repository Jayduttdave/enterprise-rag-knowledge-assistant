"""Seed production database with fictional enterprise demo corpus for Northstar Technologies.

Demonstrates:
- Multi-document factual retrieval
- Exact technical identifier search
- Temporal contradiction detection (Legacy 2025 vs Zero-Trust 2026 VPN timeout)
- Grounded citations and evidence validation
"""

import asyncio
import os
import sys

# Ensure app is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.errors import DuplicateDocumentError
from app.core.logging import get_logger
from app.database.session import get_async_session
from app.services.document_service import DocumentService

logger = get_logger("scripts.seed_production_corpus")

DEMO_DOCUMENTS = [
    {
        "filename": "Northstar_Company_Overview_2026.txt",
        "content": """NORTHSTAR TECHNOLOGIES INC. - ENTERPRISE OVERVIEW 2026

1. MISSION AND CORE VALUES
Northstar Technologies Inc. is an enterprise cloud intelligence provider founded in 2021.
Our core mission is to enable Fortune 500 enterprises to query, analyze, and automate knowledge operations safely using grounded artificial intelligence.
Our engineering principles prioritize verification over generation, deterministic attribution, and data sovereignty.

2. GLOBAL HUBS AND EMPLOYEE BASE
As of Q1 2026, Northstar operates primary engineering hubs in Bengaluru (India), San Francisco (USA), Zurich (Switzerland), and Tokyo (Japan).
The global workforce comprises 850 full-time engineers, researchers, and enterprise solutions architects.

3. FLAGSHIP PRODUCTS
- Northstar Knowledge Mesh: Real-time vector and lexical enterprise search engine.
- Northstar Guardrail Core: Fact verification, contradiction detection, and citation engine.
- Northstar SafePrompt: Context assembly with strict token budgeting and prompt injection defense.

4. LEADERSHIP
The executive team is led by Chief Executive Officer Dr. Maya Venkatesh, Chief Technology Officer Marcus Lindqvist, and Head of AI Research Dr. Aris Thorne.
""",
    },
    {
        "filename": "Northstar_Data_Retention_Policy_v3.txt",
        "content": """NORTHSTAR TECHNOLOGIES - DATA RETENTION POLICY v3.2
Approved: January 15, 2026
Applicability: Global Enterprise Operations

1. FINANCIAL AND TRANSACTION RECORDS
Under Northstar Technologies' Financial Compliance Framework, all customer billing records, invoice archives, payment logs, and audit ledgers must be retained for exactly seven (7) years following account termination.
Destruction of financial records prior to the seven-year mandate is strictly prohibited under international accounting standards.

2. CUSTOMER SUPPORT AND GENERAL CORRESPONDENCE
Standard customer support tickets, chat logs, email communications, and non-transactional customer inquiries are retained for exactly ninety (90) days from case closure.
After ninety days, customer correspondence is automatically purged from active storage unless tagged for active litigation holds.

3. SECURITY AND SYSTEM ACCESS LOGS
System authentication logs, SSH audit records, database connection logs, and network firewall logs must be preserved in encrypted cold storage for three (3) years.
All security log archives are immutably hashed and stored with cryptographic tamper-evident sealing.
""",
    },
    {
        "filename": "Northstar_Information_Security_Standard_2026.txt",
        "content": """NORTHSTAR TECHNOLOGIES - INFORMATION SECURITY STANDARD (ISS-2026)
Effective Date: March 1, 2026
Supersedes: Legacy Remote Work Guidelines 2025

1. ZERO-TRUST ACCESS CONTROL
Section 8.4 - Remote Connection Inactivity Mandate:
Under the Zero-Trust Architecture implemented in 2026, all remote VPN sessions and SSH tunnels that remain idle for greater than fifteen (15) minutes must immediately terminate and sever the network session.
Users must re-authenticate with hardware-backed Multi-Factor Authentication (FIDO2 WebAuthn token) to establish a new session.

2. CREDENTIAL MANAGEMENT AND ROTATION
All production API keys, service principal tokens, and symmetric database credentials must be automatically rotated every thirty (30) days.
Manual API key creation is prohibited in production VPCs without dual-custody approval from the Security Operations Center (SOC).

3. DATA ENCRYPTION STANDARDS
All data in transit must enforce TLS 1.3 with mandatory forward secrecy.
All persistent storage volumes, PostgreSQL databases, and cold backups must be encrypted at rest using AES-256 with customer-managed keys (CMEK).
""",
    },
    {
        "filename": "Northstar_Legacy_Remote_Policy_2025.txt",
        "content": """NORTHSTAR TECHNOLOGIES - REMOTE WORK GUIDELINES 2025 (HISTORICAL REFERENCE)
Published: February 2025
Status: Archived / Deprecated

Section 3.2 - Remote Access Persistence:
Employees connecting via the enterprise VPN may maintain persistent tunnel sessions throughout standard working shifts.
VPN tunnels shall persist for up to eight (8) hours of inactivity before requiring re-authentication or credential challenge.
Note: Superseded by ISS-2026 Zero-Trust standard as of March 2026.
""",
    },
    {
        "filename": "Northstar_Infrastructure_Architecture.txt",
        "content": """NORTHSTAR TECHNOLOGIES - CLOUD INFRASTRUCTURE ARCHITECTURE
Author: Principal Systems Architect
Classification: Internal Technical Specification

1. KUBERNETES AND COMPUTE CLUSTERS
The Northstar core platform is deployed across multiple cloud availability zones using managed container clusters.
Compute workloads run on hardened Linux nodes with strict cgroup isolation and read-only container root filesystems.

2. DATABASE AND VECTOR STORAGE
Knowledge storage leverages PostgreSQL 16 with the pgvector extension for dense vector similarity indexing.
Document text chunks are embedded as 384-dimensional normalized vectors using sentence-transformers (all-MiniLM-L6-v2).
Vector search is indexed using Hierarchical Navigable Small World (HNSW) graphs with parameters m=16 and ef_construction=64.
Sparse lexical search utilizes native PostgreSQL tsvector full-text search with Generalized Inverted (GIN) indexing.

3. DISASTER RECOVERY TARGETS
Recovery Point Objective (RPO): 5 minutes across transactional databases.
Recovery Time Objective (RTO): 15 minutes for regional cluster failover.
Automated database snapshot backups occur every 6 hours with continuous Write-Ahead Log (WAL) archiving.
""",
    },
]


async def seed_corpus() -> None:
    print("=== Seeding Northstar Technologies Demo Corpus ===")
    ingested_count = 0

    async for db in get_async_session():
        doc_service = DocumentService(db)

        for doc_item in DEMO_DOCUMENTS:
            filename = doc_item["filename"]
            content_bytes = doc_item["content"].encode("utf-8")

            try:
                print(f"Ingesting: {filename} ({len(content_bytes)} bytes)...")
                res = await doc_service.ingest_document(
                    file_bytes=content_bytes,
                    original_filename=filename,
                )
                print(f"  [OK] Ingested '{filename}' -> ID: {res.document_id}, Status: {res.status}")
                ingested_count += 1
            except DuplicateDocumentError:
                print(f"  [SKIP] '{filename}' is already ingested in database.")
            except Exception as e:
                print(f"  [ERROR] Ingestion failed for '{filename}': {e}")

        break  # Process single session

    print(f"\nCorpus seeding complete: {ingested_count} newly indexed documents.")


if __name__ == "__main__":
    asyncio.run(seed_corpus())

