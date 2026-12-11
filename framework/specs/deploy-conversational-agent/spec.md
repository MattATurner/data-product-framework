# Deploy Conversational Agent Specification

## Purpose

Expose a governed conversational analytics agent grounded strictly in a data product's published warehouse output ports and business glossary definitions, with required conversational tooling available at initial deployment time.

## Requirements

### Requirement: Grounded warehouse and catalog context
A conversational agent declared by a product SHALL ground exclusively on the product's declared table, view, or materialized view output ports and business glossary definitions, and MUST NOT invent undeclared relations or bypass column masking and row-access policies.

#### Scenario: Generating an agent specification
- **WHEN** a product enables a conversational agent in its manifest
- **THEN** deterministic generation SHALL emit the agent specification, API payload, compiled system instruction, and grounded evaluation questions citing the declared output ports and glossary terms

### Requirement: Signed semantics parity
Any change to the conversational agent's grounded output ports, system instruction, or glossary grounding toggle SHALL invalidate the product's semantic digest until re-signed by the business owner.

#### Scenario: Modifying agent instructions after sign-off
- **WHEN** a product owner modifies the conversational agent's system instruction or grounded ports after business sign-off
- **THEN** the design gate SHALL reject the stale sign-off until the updated semantics are re-signed

### Requirement: Least-privilege conversational access
A product with a conversational agent enabled SHALL generate least-privilege consumer access bindings scoped to the declared agent readers (or inheriting the product's declared reader principals).

#### Scenario: Rendering agent access bindings
- **WHEN** infrastructure artefacts are generated for a product with an enabled conversational agent
- **THEN** the generated access module SHALL bind conversational agent consumer and query execution permissions for the declared reader principals

### Requirement: Conversational tooling availability at initial deploy
Initial workspace deployment and agent deployment SHALL verify that required conversational data tooling is installed, and SHALL install missing dependencies non-interactively unless explicitly skipped.

#### Scenario: Missing conversational data tools at initial deploy
- **WHEN** a workspace is bootstrapped or an agent is deployed without conversational data tools installed
- **THEN** the deployment workflow SHALL install the missing tools non-interactively before provisioning or verifying the conversational agent
