# V1_SPEC

## Overview
Idea Validator V1 is an internal tool that turns a rough business idea into a structured validation package. It helps one operator decide whether an idea is worth testing further by generating research, a narrow offer, and public-facing validation assets that require review before use.

## Goals
- Capture raw ideas
- Generate structured research
- Generate one narrow, testable offer
- Generate validation assets
- Persist all outputs
- Create review records for public-facing content
- Expose the workflow through a simple internal API

## Non-goals
- Autonomously posting to communities
- Sending outbound messages automatically
- Running paid ads directly
- Browser automation
- User auth or multi-tenant support
- Billing or payment integrations in V1
- Complex agent frameworks

## Workflow
1. Create idea
2. Run research stage
3. Run offer stage
4. Run asset stage
5. Persist outputs
6. Create review records
7. Mark idea ready for review

## Definition of done
V1 is complete when the full workflow can be run locally and outputs can be inspected and reviewed.
