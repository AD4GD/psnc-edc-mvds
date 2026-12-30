# PCSS Trust Framework: core specification

Version 0.2.

This document contains the core of the PCSS Trust Framework (PTF), which comprises the rules that
apply in every data space using PTF. It is independent of any particular sector, project or
country. Where a data space has to make its own choice, the core defines a numbered profile
parameter (P1, P2 and so on) instead of a fixed value. Section 14.1 lists all parameters, which each
data space sets in its own profile based on the [profile template](profiles/template.md).

Paragraphs starting with **Open:** mark decisions that are still pending, and Annex A lists them in
one place. Values written in angle brackets, such as **\<membership validity\>**, are placeholders for
deadlines, periods and service levels that have not been decided yet. Annex B lists them. The [overview](README.md) describes how the documents relate to each other.

## Introduction

### Purpose and scope

*What is the framework for, and what is outside its scope?*

PTF defines how organisations in a data space identify one another, how they are admitted, how they
prove facts about themselves and how they exchange data under agreed policies. It forms the trust
layer of a data space, positioned below the data space's own rulebook and above the connector
software that applies the rules.

The framework consists of two parts. The core (the introduction and sections 1 to 13) is identical
in every data space, while the profile (section 14) contains the values each data space sets for
itself.

The core covers participant identity, admission, credentials and their verification, the shared
services that support them, and the minimum governance, legal and operational rules on which these
depend. The following topics are outside its scope, as they are either governed by other documents
or cannot be addressed by a trust framework:

- data models and vocabularies of the exchanged data
- consent of the natural persons to whom the data relates, which remains the responsibility of the
  participant sharing that data
- technical enforcement of usage rules after the data has left the provider
- pricing, billing and payment

A provider's decision on who may obtain its data, including a decision on an individual request
(12.7), is not consent in this sense and is within the scope of PTF.

### Principles

*Which principles guide the framework and settle cases the rules do not cover?*

The framework is based on seven principles. Where the rules do not address a situation, the
governing authority decides in accordance with them.

1. **Lightweight design.** A rule is included only if its application is verified or a party is
   accountable for it.
2. **Decentralised verification.** Participants verify each other's credentials without relying on
   a central service at the time of the exchange.
3. **Federation.** Existing communities join without changing their internal rules or platforms.
4. **Data remains with its holder.** No shared service stores or relays the exchanged data.
5. **Open standards.** Every technical rule refers to a public standard, and no rule requires a
   specific product.
6. **Equal rules.** The operator of the shared services is bound by the same rules as any other
   participant.
7. **Proportionate requirements.** Requirements increase with the degree of reliance others place
   on a role. For example, a profile can require a higher assurance level from issuers than from
   other participants (P6).

### Glossary

*What do the terms used in this document mean?*

| Term | Definition | Name in Eclipse EDC and the protocols |
| --- | --- | --- |
| Trust framework | The complete set of governance, legal and technical rules defined by this document together with a profile. The use of the term is explained in the [overview](README.md#terminology). | |
| Data space | A group of participants that exchange data under one PTF profile, identified by its identifier and name (P1). | |
| Governing authority | The body that owns the profile, admits participants and appoints issuers. | |
| Participant | A legal entity admitted to the data space, or a natural person where the profile permits it (3.1). | a participant context, which in a virtual connector is one tenant |
| Community | A participant that represents its own members, such as a platform, consortium or association. It holds no separate role, but it can be appointed as an issuer for its members (9.2) or to register them (3.4). | |
| Recognised data space | Another data space whose issuers are on the trusted issuer list under a recognition agreement (7.2). Its members are not participants of this data space. | |
| Trust anchor | A party whose statements the data space accepts without further proof. In PTF, this is the governing authority. | |
| Issuer | An organisation appointed by the governing authority to issue PTF credentials. Issuers of external credentials are recognised rather than appointed (9.2). | |
| Credential | A W3C verifiable credential of one of the types defined in section 10. | a verifiable credential, presented through the Decentralized Claims Protocol (DCP) |
| Holder | The participant that holds and presents a credential. In PTF, the holder is always the subject of the credential. A holder is not to be confused with a rights holder. | |
| Rights holder | The party that holds the rights over data. It can be the provider itself, a member registered through a community (3.4) or a party outside the data space (12.9). | |
| Verifier | The participant that verifies a credential. | |
| Hosted participant | A participant whose connector, wallet and keys are operated by a hosting provider. | a tenant of a virtual connector and Identity Hub operated by the hosting provider |
| Shared service | A service operated for the whole data space (section 11). | |
| Connector | The component a participant uses to communicate over the Dataspace Protocol. | the control plane and the data plane |
| Wallet | The component in which a participant stores its credentials and from which it presents them. | the Identity Hub |
| Offering | A dataset or service published together with a visibility policy and a contract policy (12.1). | an asset with a contract definition, published over the Dataspace Protocol (DSP) as a dataset with its offers |
| Visibility policy | The policy of an offering that defines which participants can see it. | the access policy of a contract definition |
| Contract policy | The policy of an offering that defines which participants can conclude an agreement for it. | the contract policy of a contract definition |
| Agreement | The result of a successful contract negotiation between two participants. | a contract agreement |
| Access authorization | A provider's decision on an individual request that lets a participant conclude agreements for some of its offerings. It takes effect through the policies of the provider's connector, an authorization registry or an AccessAuthorizationCredential, and its holder can pass it on where the provider allows it (12.7). | |
| Delegation | Acting on behalf of another party under a DelegationCredential (12.5). It does not cover passing one's own access on to others, which is part of access authorization (12.7). | |
| Profile | The values a data space sets for the variable parts of PTF (section 14). | |

The third column gives the name of the corresponding element in Eclipse EDC, on which the reference
implementation is based, and in the protocols it implements. As EDC calls the visibility policy its
access policy, PTF does not use the term "access policy", so that it cannot be mistaken for the
contract policy.

### Normative language

*How are mandatory and optional rules marked?*

The key words MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are to be interpreted as described in
[RFC 2119](https://www.rfc-editor.org/rfc/rfc2119). A statement that contains none of these key words is explanatory and does not constitute a
requirement.

A profile MAY turn a SHOULD into a MUST, but it MUST NOT weaken a MUST.

### Supported use cases

*Which data sharing use cases does the framework support?*

PTF describes a data exchange along three dimensions: who may obtain the data, on whose behalf it is
provided or obtained, and how it moves. The table lists the cases of each dimension and the part of
the framework that covers them.

| Dimension | Case | Covered by |
| --- | --- | --- |
| Who may obtain the data | any participant | the Members policy (12.3) |
| Who may obtain the data | participants with a verified attribute or a given identity | the policy constraints and standard policies (12.2, 12.3) |
| Who may obtain the data | participants that the provider approves on each request | the [access authorization module](modules/access-authorization.md) (12.7) |
| Who may obtain the data | participants to which an approved participant passes its access on, where the provider allows it | the [access authorization module](modules/access-authorization.md) (12.7) |
| On whose behalf | the provider holds the rights itself | agreements (12.4) |
| On whose behalf | the provider offers data of another rights holder | registration of the rights holder (3.4), otherwise 12.9 |
| On whose behalf | the consumer obtains data on behalf of another party | the [delegation module](modules/delegation.md) (12.5) |
| How the data moves | the consumer retrieves it, or it is delivered to a destination the consumer specifies | delivery (12.8) |
| How the data moves | a service returns a result derived from the consumer's input | services (12.8) |
| How the data moves | a computation runs where the data is held and only its result leaves | services (12.8) |
| How the data moves | the provider delivers new data whenever it becomes available, over a period | subscriptions (12.8) |

Every exchange takes place between two participants. Members of different communities and public
administrations take part as regular participants (3.1, 3.4) and need no case of their own. Data
exchange with members of other data spaces is covered by federation (section 7), and exchange with
other organisations outside the data space is not covered. Each profile maps the use cases of its
data space to these cases (P22).

### Structure of this specification

*How is this specification organised?*

The rules are grouped by the three layers of a trust framework. The governance layer defines the
rules, the legal layer makes them binding through the agreements participants sign, and the
technical layer enforces them in every data exchange. Section 14 describes how a data space adopts
the framework through a profile. Select a layer to go to its part of the specification.

[![Governance layer](img/layer-governance.svg)](#governance-layer)

[![Legal layer](img/layer-legal.svg)](#legal-layer)

[![Technical layer](img/layer-technical.svg)](#technical-layer)

## Governance layer

The governance layer defines who runs the data space, how decisions are made and how
organisations join, take part and leave. It also covers assurance, operations, funding and
federation with other data spaces.

### 1. Roles

#### 1.1 Role catalogue

*Which roles exist, and what is each role responsible for?*

PTF defines five roles. Provider and consumer are not separate roles, as any participant can offer
data, use data, or both. A participant that represents its own members, such as a data sharing
initiative, is called a community. It holds no separate role, but it can be appointed as an issuer
for its members (9.2) or to register them (3.4).

![Roles in PTF](img/roles.svg)

| Role | Responsibility |
| --- | --- |
| Governing authority | Owns the profile, decides on admission, suspension and exclusion, appoints issuers and publishes the trusted issuer list. |
| Issuer | Verifies applicants and issues, renews and revokes credentials within the scope assigned by the governing authority. |
| Participant | Offers data, uses data, or both. |
| Shared-service operator | Operates one or more shared services at the service levels defined in 11.3. |
| Hosting provider | Operates connectors, wallets and keys for hosted participants. |

#### 1.2 Combining roles

*Can one organisation hold several roles, and which combinations are not allowed?*

An organisation MAY hold several roles, subject to two restrictions. An issuer MUST NOT issue its
own MembershipCredential, which is issued instead by the governing authority or by another issuer.
A hosting provider MUST keep the keys and credentials of each hosted participant separate from its
own and from those of all other hosted participants.

#### 1.3 Appointed roles

*Which roles require an appointment by the governing authority, and what is checked before it?*

Issuers, shared-service operators and hosting providers hold positions of trust and therefore
require a written appointment by the governing authority. The same applies to a community that
registers its members (3.4), which holds no separate role. Prior to the appointment, the governing
authority verifies that the organisation meets the security baseline in 13.2 and the requirements
of the role (10.2, 11.2 and 9.5). This does not apply to issuers of external credentials, which are
recognised as described in 9.2. In the diagram in 1.1, they are the three roles appointed in writing.

#### 1.4 Operators and intermediaries

*How many issuers and operators can a data space have, and how are intermediaries treated?*

A data space has exactly one governing authority. It MAY have several issuers, several hosting
providers and several operators of the same type of shared service. Third-party services, such as
applications, analytics or data intermediaries, join as regular participants and receive no
special level of trust.

### 2. Governance

#### 2.1 Governing authority

*Who is the governing authority, and in what legal form?*

Each profile names the governing authority of its data space (P2). The governing authority MUST be a
legal entity or a body acting under a written mandate from one, such as a project consortium acting
through its coordinator.

#### 2.2 Bodies and decision rights

*Which bodies exist, and which decisions belong to each of them?*

PTF requires three functions. The profile assigns each function to a body (P3), and in a small data
space a single body MAY perform all three.

| Function | Decision rights |
| --- | --- |
| Steering | the profile, the appointment of issuers and operators, the exclusion of participants, and appeals |
| Admission | individual admissions, warnings and suspensions |
| Technical | credential schemas, the policy vocabulary, and the required standards and versions |

#### 2.3 Participant representation

*How are participants represented in decisions?*

Participants MUST have a channel through which they can propose changes and be consulted on changes
that affect them. The profile defines this channel (P4), for example a general assembly, a board
seat or a public comment period.

#### 2.4 Change management of the framework

*How is the framework changed, versioned and announced?*

The core and each profile carry a version number in the form `MAJOR.MINOR`.

A minor change adds or clarifies content without affecting existing participants and takes effect
upon publication. A major change can require action from participants and MUST therefore be
announced at least **\<major change notice\>** days before it takes effect, together with a description of the required
changes.

Each MembershipCredential states the profile version under which it was issued. The specification
and its version history are publicly available.

### 3. Participation lifecycle

#### 3.1 Eligibility

*Who may join the data space?*

Legal entities are eligible, such as companies, public bodies, associations and research
organisations. A profile MAY also admit natural persons who conduct a registered economic activity,
such as farmers, and MAY limit their admission to registration through a community (3.4, P25).
Other natural persons do not become participants and take part through a participant instead, for
example a community they belong to or an organisation acting on their behalf.

A profile MAY define additional criteria, such as a sector, a country or membership of a recognised
community (P5).

#### 3.2 Admission checks

*What is verified about an applicant, and with what evidence?*

Before admission, the issuer verifies the following:

| Check | Evidence |
| --- | --- |
| The applicant exists | its legal identifier (9.1), found in an official register |
| The person applying is authorised to act for the applicant | a declaration by an authorised representative and control of an email address in the applicant's domain |
| The applicant accepts the rules | the signed accession agreement (8.1) |
| The applicant controls its identifier | proof of control of its DID (step 4 in 3.3) |

For a natural person registered through a community (3.4), confirmation of an email address replaces
control of an email address in the applicant's domain, as such a person usually has no domain.

Two assurance levels are defined. At the **basic** level, the issuer verifies the register entry
and the email domain. At the **substantial** level, the accession agreement additionally carries a
qualified electronic signature, or the representative's authority is confirmed in the register. The
profile sets the required level for each role (P6).

The issuer keeps a record of the checks performed for the duration of the membership and for the
retention period in 12.6 thereafter.

A community appointed as an issuer MAY rely on its earlier verification of a member, provided that
this verification covered the same four checks.

#### 3.3 Onboarding procedure

*What are the steps from application to active participation?*

The onboarding procedure consists of seven steps:

1. **Application.** The applicant submits its name, legal identifier, country, contact person and
   requested roles through the onboarding portal of the governing authority or, for members of a
   community, through the community's platform (3.4).
2. **Verification.** The issuer performs the first three admission checks in 3.2. The fourth check
   takes place in step 4.
3. **Decision.** The admission function approves or rejects the application and states the reason
   for any rejection. The decision SHOULD be made within **\<admission decision time\>** working days.
4. **Set-up.** The applicant sets up a connector and a wallet, or engages a hosting provider to do
   so, and proves control of its DID by signing a challenge with a key from its DID document.
5. **Issuance.** The issuer issues the MembershipCredential (10.1) into the applicant's wallet.
6. **Testing.** The applicant passes the onboarding conformance test (4.1).
7. **Activation.** The participant is listed in the participant directory (11.1) and can publish
   offerings and negotiate agreements.

#### 3.4 Registration through a community

*How do members of a community join through the community's own platform?*

The governing authority MAY appoint a community to register its members (P26). Its members then
join through the community's platform and do not use the onboarding portal. Offerings and
agreements are made in each member's own name, so that it is clear which offering belongs to which
member. Registration follows the onboarding procedure (3.3) with the following differences:

1. **Application and agreement.** The member applies and signs the accession agreement (8.1) in the
   community's platform. The member's acceptance MUST be explicit and is recorded by the community.
   Acceptance of the platform's own terms of use does not count as acceptance of the accession
   agreement. The community submits the application and the signed agreement to the issuer through
   the issuer's interface.
2. **Verification.** The community performs the admission checks (3.2) and confirms them in the
   application. The issuer relies on this confirmation and repeats the checks that the profile
   specifies (P26), such as looking up the identifier in the register.
3. **Set-up.** Unless the member operates its own connector and wallet, it is hosted by a hosting
   provider (9.5).
4. **Issuance.** The issuer issues the MembershipCredential with the community in the `memberOf`
   claim (10.1) and returns the result to the community's platform, which shows it to the member.

The community is accountable for the checks it confirms. If it registers a member that does not
meet the admission criteria, the governing authority MAY suspend or withdraw its appointment. Where
the community manages a member's offerings and agreements through its platform, it acts only on
that member's instructions given in the platform and keeps a record of them (12.6). When a member
leaves the community, the community
notifies the issuer, which revokes the member's credential (10.6). The member MAY then apply again
directly or through another community.

A community appointed as an issuer (9.2) can register its members in the same way and issue their
credentials itself.

A community that uses the data of its members in its own offerings, for example in an aggregate of
the data of many members, obtains the data of each member through an agreement with that member
(12.4). The offering is made in the community's name, and the agreements state what the community
may do with the data, including whether it may offer results derived from it.

#### 3.5 Ongoing obligations

*What must a participant keep doing after admission?*

Following admission, a participant MUST:

- keep its registered data up to date and report changes within **\<change reporting period\>** days, so that its credentials
  can be reissued (10.4)
- keep its DID document, connector and wallet reachable and its keys protected (9.4)
- honour the agreements it concludes
- retain evidence of its transactions (12.6)
- report security incidents (5.1)
- remain conformant with the current version of its profile (section 13)
- renew its credentials before they expire (10.4)

For a member registered through a community, the community or the member's hosting provider MAY
perform these obligations on the member's behalf, as agreed between them. The member remains the
party to the accession agreement.

#### 3.6 Withdrawal and downgrade

*How does a participant leave the data space or give up a role?*

A participant MAY withdraw at any time with **\<withdrawal notice\>** days' notice. Upon withdrawal, its credentials are
revoked and it is removed from the directory. Agreements already concluded remain binding for their
term unless both parties agree to terminate them.

A participant MAY also relinquish a role while remaining a member. In that case, the corresponding
credential is revoked or reissued without that role.

#### 3.7 Warnings, suspension and exclusion

*When is a participant warned, suspended or excluded, by whom, and how can it appeal?*

Measures for breaches of the rules are applied according to their severity:

| Measure | Applies to | Effect | Decided by |
| --- | --- | --- | --- |
| Warning | a breach that can be remedied | a period of at least **\<remedy period\>** days to remedy the breach | admission function |
| Suspension | an unremedied breach, or an incident that endangers other participants | credentials suspended and no new agreements | admission function, with immediate effect in an emergency |
| Exclusion | a serious or repeated breach | credentials revoked and removal from the directory | steering function |

The governing authority MUST hear the participant before an exclusion. The participant MAY appeal a
suspension or an exclusion to the steering function within **\<appeal period\>** days.

### 4. Assurance and risk

#### 4.1 Compliance checking

*How is compliance established?*

Compliance is established through self-declaration and automated testing rather than audits. At
onboarding, a participant declares compliance with sections 3.5 and 13 and passes the onboarding
conformance test. The test verifies that the participant's DID resolves, that its wallet presents a
valid MembershipCredential and that its connector answers a catalogue request and rejects an
unauthenticated one.

The governing authority reviews the holders of appointed roles before appointing them. This version does not
include third-party certification.

#### 4.2 Frequency and responsibility

*How often is compliance checked, and by whom?*

The conformance test is repeated at each credential renewal and after each major change. Appointed
roles are reviewed every **\<appointed role review interval\>** months. The governing authority MAY test any participant at any time
following an incident or a complaint.

#### 4.3 Risk assessment

*Which risks does the framework address, and which does it accept?*

The table below lists the principal risks and their mitigations. The governing authority reviews it
every **\<risk review interval\>** months.

| Risk | Mitigation |
| --- | --- |
| An organisation is admitted under a false identity | admission checks and assurance levels (3.2) |
| An issuer key is compromised | key store requirements (9.4), removal from the trusted issuer list (9.3) and reissuance of the affected credentials |
| A participant key is compromised | emergency suspension within **\<emergency suspension time\>** hours (10.6) and key rotation (9.4) |
| A revoked participant continues to exchange data | status check on every request (10.5) |
| A shared service is unavailable | no shared service on the data path, and cached lists (9.3, 10.6) |
| The catalogue service shows an offering to participants that may not see it | indexing only where the visibility policy admits the catalogue service, evaluation of the visibility policy for each search, and a credential issued only to the appointed operator and revocable (10.1, 12.1) |
| Data of a rights holder is offered without its permission | registration of the rights holder as a participant (3.4), and otherwise the provider's obligation to hold the rights holder's authorization, with liability (8.2, 12.9) |
| A provider's offering is shown to the public against the provider's will | a public listing only where the profile permits it, limited to offerings open to all members, and the provider's option to restrict the visibility policy (12.1, P27) |
| A recognised data space admits members under weaker checks | equivalent checks required by the recognition agreement, the block list and the ending of the recognition (7.2, 7.3) |
| A hosting provider misuses the keys it holds | separate key stores and a contractual obligation (9.5), with the residual risk accepted |
| Data is misused after transfer | contract terms only (12.3), with the risk accepted and out of scope |

### 5. Operations

#### 5.1 Incident management

*How are security incidents reported and handled?*

A participant MUST report any security incident that can affect others, such as a compromised key
or a breached connector or wallet, to the governing authority within **\<incident reporting time\>** hours of becoming aware of
it. The governing authority informs the affected participants and decides on any suspension. Each
incident is closed with a brief written report.

#### 5.2 Operational change management

*How are changes to shared services announced?*

Changes to shared services that affect participants are announced at least **\<service change notice\>** working days in
advance. Changes to schemas, the policy vocabulary or the required versions follow the procedure in
2.4.

#### 5.3 Reporting

*What does the governing authority report to participants?*

The governing authority publishes, at least every **\<reporting interval\>** months, the number of participants, admissions,
suspensions and exclusions, the availability of the shared services, the incidents that occurred
and the changes made to the framework.

#### 5.4 Support and communication

*Where do applicants and participants get support?*

The governing authority provides a single point of contact for applicants and participants and a
dedicated channel for announcements. Each participant maintains an up-to-date operational contact
and security contact.

### 6. Business model

#### 6.1 Costs

*Who pays for the shared services?*

Each participant bears the cost of its own connector and wallet, or of its hosting. The profile
specifies who bears the cost of the shared services (P17).

#### 6.2 Fees

*Are there fees, and for what?*

The core does not set any fees. A profile MAY introduce membership or service fees (P18), which MUST
be public and identical for comparable participants.

#### 6.3 Sustainability

*How is the data space funded after the founding project ends?*

A profile MUST specify who will operate and fund the shared services after the founding project
ends, or state that this has not yet been decided and by when a decision will be made (P19).

### 7. Federation

#### 7.1 Forms of federation

*How does a data space connect with other data spaces?*

Data spaces connect through their trust anchors and not through their shared services. The
onboarding portal and the issuer service of a data space serve only its own admissions, and
participants verify each other's credentials directly (10.5). A member of another data space
therefore never uses the shared services of this data space, and each data space keeps its own
rules, onboarding and services.

PTF provides two forms of federation:

| Form | Applies to | Effect |
| --- | --- | --- |
| Recognition | a data space whose issuers issue MembershipCredentials as defined in 10.1, for example another PTF data space of the same sector in a different region | The issuers of the other data space are added to the trusted issuer list for the MembershipCredential, and its members exchange data with participants of this data space using their own credentials (7.2 to 7.4). |
| Admission of individual members | a data space whose credentials or protocols differ, for example a data space built on another framework | Members of the other data space join this data space as participants, and evidence from their own data space is used in their admission checks (7.5). |

Recognition is one-directional unless both data spaces grant it. A member of a data space that is
not recognised is treated as an organisation outside the data space.

#### 7.2 Recognition agreement

*What do two governing authorities agree on before a recognition?*

A recognition is based on a written agreement between the two governing authorities, which covers
at least the following:

- the recognised issuers and the population for which each is recognised (9.3)
- whether the recognition is mutual or one-directional
- the admission checks and assurance levels of the other data space, which MUST be at least
  equivalent to those of this data space (3.2, P6)
- the notification of suspensions, exclusions and security incidents concerning members, within
  **\<federation notice time\>** hours
- the duration of the recognition and the conditions under which either party ends it

Before a recognition takes effect, the governing authority verifies that the other data space uses
the standard versions in force (P12) and DID methods that the connectors of this data space can
resolve (9.1). It also runs the onboarding conformance test (4.1) with at least one member of the
other data space. Recognised data spaces are listed in the profile (P20). When a recognition ends,
the governing authority removes the recognised issuers from the trusted issuer list, and the
members of the other data space lose access once verifiers refresh the list (9.3).

#### 7.3 Members of recognised data spaces

*What can members of a recognised data space do, and how are they excluded?*

A member of a recognised data space does not become a participant of this data space. It remains
bound by the rules of its own data space, does not sign the accession agreement (8.1) and is not
listed in the participant directory. Its agreements with participants of this data space are
concluded under 12.4.

A policy admits members of a recognised data space only if it names that data space in a
`dataSpace` constraint (12.2). Every other policy, including the Members policy (12.3), admits only
participants of this data space. A provider therefore decides for each offering whether it is open
to recognised data spaces.

The governing authority cannot revoke the credentials of a member of a recognised data space. If
such a member breaches the rules of this data space or an agreement, the governing authority
informs the governing authority of the other data space. It MAY also add the member's DID to a
block list, which it publishes together with the trusted issuer list (9.3). Verifiers MUST reject
the credentials of a DID on the block list.

#### 7.4 Discovery across data spaces

*How do participants find the participants and offerings of a recognised data space?*

Within a recognition, each data space makes its participant directory (11.1) available to the other
through a read interface that returns, for each participant, its DID, name, country and connector
endpoint. Participants and the catalogue service (11.1) of each data space MAY use the directory of
the other to reach its connectors. The catalogue service lists offerings of a recognised data space
under the same rules as offerings of its own data space (12.1).

#### 7.5 Admission of members of other data spaces

*How does a member of a data space that is not recognised join?*

A member of a data space that cannot be recognised joins as a participant of this data space
through the onboarding procedure (3.3). A profile MAY accept its entry in the participant registry
of its own data space, or a credential issued there, as evidence for the admission checks (3.2,
P21). The participant then holds a MembershipCredential of this data space and is bound by all of
its rules.

A profile MAY also accept credentials of other frameworks as external attribute credentials (10.1),
for example a certification issued under another framework. The claims of the MembershipCredential
are designed to be mappable to other frameworks.

## Legal layer

The legal layer makes the rules binding. It defines the agreements participants conclude,
liability, applicable regulation and the resolution of disputes.

### 8. Legal

#### 8.1 Agreements

*Which agreements are concluded, and between whom?*

| Agreement | Parties | Subject |
| --- | --- | --- |
| Accession agreement | participant and governing authority | acceptance of PTF and the profile, the obligations in 3.5 and the measures in 3.7 |
| Appointment | holder of an appointed role and governing authority | scope, service levels and continuity |
| Hosting agreement | hosted participant and hosting provider | the requirements in 9.5 |
| Data agreement | provider and consumer | the agreement concluded under 12.4, without a separate document |

A member registered through a community signs the accession agreement in the community's platform
(3.4).

PTF will provide a template for the accession agreement. A data space with an existing rulebook or
code of conduct references it in its accession agreement and states which document prevails (P14).

**Open:** the accession agreement template, which is yet to be drafted.

#### 8.2 Liability

*Who is liable for what?*

Each participant is liable for the data it offers and for its use of the data it receives. An
issuer is liable for the correct performance of the admission checks, but not for the conduct of
the participants it has admitted. Shared-service operators are liable within the terms of their
appointment. Liability limits and the governing law are set in the accession agreement (P15).

**Open:** the liability limits and the governing law, subject to legal review.

#### 8.3 Regulatory compliance

*Which regulations apply, and who ensures compliance with them?*

PTF does not replace any legal obligation. Each participant remains responsible for compliance with
the GDPR, the Data Act, the Data Governance Act and competition law in respect of its own
activities. A participant offering data intermediation services under the Data Governance Act
fulfils the obligations of that role itself. A profile MAY name further regulation that applies in
its data space (P16).

The directory and the credentials contain only organisation data and business contact details. For
a natural person admitted under 3.1, they contain only the data that identifies its economic
activity.

#### 8.4 Dispute resolution

*How are disputes resolved?*

Disputes are resolved in three stages:

1. The parties first attempt to settle the dispute directly.
2. Either party MAY request mediation by the governing authority, in which case both parties
   provide their evidence (12.6).
3. If mediation is unsuccessful, the dispute is referred to the court or arbitration body named in
   the accession agreement.

## Technical layer

The technical layer enforces the rules in every data exchange. It defines identifiers and keys,
credentials, the shared services, the rules for offerings, policies and agreements, and the
required standards.

### 9. Identity and trust anchors

#### 9.1 Participant identifiers

*How is an organisation identified, which DID methods are allowed, and how is the identifier linked
to its legal identity?*

Each participant is identified by a single DID. Every data space accepts the `did:web` method, and
every connector MUST be able to resolve it. A `did:web` DID MUST be hosted under a domain controlled
by the participant or by its hosting provider. A participant has exactly one DID per data space,
and a change of DID requires a new credential. The only exception is the operator of a catalogue
service, which uses a separate DID for that service (12.1).

A profile MAY permit further DID methods in its data space (P24). A method qualifies only if it
meets all of the following requirements:

- its DID document can list service endpoints, which the Decentralized Claims Protocol needs to
  find the participant's credential service
- it supports key rotation (9.4)
- every connector in the data space can resolve it
- it can be resolved without calling a central service for each verification

The DID is linked to the participant through the MembershipCredential, which carries the
participant's legal identifier. Accepted legal identifiers are the VAT number, the EORI number, the
LEI and a national business register number together with its country. A profile MAY restrict this
list (P7). For natural persons (3.1), a profile MAY also accept the number of another national
register of economic activities, such as a register of agricultural holdings (P7).

#### 9.2 Trust anchors

*Who are the trust anchors, and how are issuers appointed or recognised?*

The governing authority is the sole trust anchor. It appoints the issuers (P8) and specifies for each
issuer the credential types it may issue and the population it may issue them to, for example
"membership credentials for the members of community X".

Issuers of external credentials (10.1) are recognised rather than appointed. The governing authority
adds such an issuer to the trusted issuer list for the external credential types only, which gives
it no other role in the data space.

PTF does not require X.509 or eIDAS certificates. A profile MAY require a qualified electronic
signature on the accession agreement (3.2).

#### 9.3 Trusted issuer list

*How is the list of trusted issuers published and used?*

The governing authority publishes the trusted issuer list, which states for each issuer its DID,
the credential types it may issue, the population it may issue them to and the validity period of
its appointment or recognition.

The list MUST be available at a stable public URL and MUST be signed by the governing authority. A
verifier MUST accept a credential only if its issuer is on the list for that credential type at the
time of verification, and MUST refresh its copy of the list at least every **\<issuer list refresh interval\>** hours. In a data space
with a single issuer, the list MAY be distributed as static configuration.

The list is published as a credential issued by the governing authority and secured as described in
10.3. Connectors load it from its URL and refresh it automatically.

#### 9.4 Key management

*Where are keys stored, which algorithms are allowed, and how are keys rotated?*

Signing keys MUST be generated and stored in a key store that does not release the private key,
such as a vault or a hardware security module. New keys MUST use EdDSA (Ed25519) or ECDSA (P-256),
and RSA is not permitted for new keys.

A participant SHOULD rotate its signing key at least every **\<key rotation interval\>** months and MUST rotate it immediately
after a suspected compromise. During rotation, the new key is added to the DID document first, and
the old key is removed once no valid signature depends on it. An issuer MUST keep retired keys
resolvable for as long as credentials signed with them remain valid.

#### 9.5 Hosted participants

*Who holds the keys and identity of a participant that does not run its own infrastructure?*

A hosting provider MAY operate the connector, wallet, DID document and keys on behalf of a
participant, subject to the following conditions:

- The hosted participant remains the party to the accession agreement and to its own agreements.
- The hosting provider MUST use a separate key and credential store for each hosted participant.
- The hosting provider MUST NOT sign on behalf of a hosted participant without that participant's
  instruction.
- A hosted participant MUST be able to change provider. The hosting provider hands over the
  configuration, and the participant receives new credentials for its new DID.

The DID of a hosted participant MAY be hosted under the domain of the hosting provider (9.1).

### 10. Credentials

#### 10.1 Credential catalogue

*Which credentials exist, and what does each of them mean?*

PTF defines one mandatory credential, the MembershipCredential, and three optional credentials, the
DelegationCredential, the AccessAuthorizationCredential and the FederatedCatalogCredential. In addition, each profile MAY accept its
own attribute credentials.

**MembershipCredential.** The MembershipCredential confirms that the holder is an admitted
participant. It is used in every data space and contains the following claims:

| Claim | Description |
| --- | --- |
| `id` | the holder's DID |
| `legalName` | the registered name of the participant |
| `legalIdentifier` | `type` (`vat`, `eori`, `lei` or `nationalRegister`) and `value` (9.1) |
| `country` | the country of registration as an ISO 3166-1 alpha-2 code |
| `dataSpace` | the identifier of the data space |
| `profileVersion` | the profile version under which the credential was issued |
| `assuranceLevel` | `basic` or `substantial` (3.2) |
| `memberOf` | optional: the DID of the community that onboarded the holder |

**Attribute credentials.** A profile MAY accept further credentials attesting an attribute of the
holder, such as a role, a sector or a certification. These are listed as the profile's accepted
credentials (P9), each with its credential type and schema, the authorised issuers (9.3), the
attested fact and the maximum validity.

An attribute credential is either defined by the profile, which then publishes its schema (10.3), or
defined by another framework or authority. A credential of the second kind, referred to as
external, is referenced rather than copied and is not modified by the profile. An external
credential is accepted only if all of the following conditions are met:

- its issuer is on the trusted issuer list for that credential type (9.3)
- it is presented using the Decentralized Claims Protocol, in a data model and proof format
  supported by the verifier (10.3, 13.1)
- its subject is the participant's DID (9.1)
- its revocation status can be checked (10.6)

An external issuer manages its credentials and its status list under the rules of its own
framework, and the deadlines in 10.6 do not apply to it. The governing authority does not instruct
external issuers. If the holder of an external credential is no longer to be trusted, the governing
authority acts on the holder's MembershipCredential (3.7), which removes access regardless of any
external credentials the holder presents. If the external issuer itself is no longer trusted, the
governing authority removes it from the trusted issuer list for the affected credential types
(9.3).

An attribute credential, whether profile-defined or external, MUST NOT replace the
MembershipCredential, the DelegationCredential or the AccessAuthorizationCredential. Membership is
proven exclusively with a MembershipCredential, acting on behalf of another party exclusively with a
DelegationCredential, and a provider's approval of an individual request, where a credential proves
it, exclusively with an AccessAuthorizationCredential.

**DelegationCredential.** The DelegationCredential confirms that the holder may act on behalf of
another party. It is specified in the [delegation module](modules/delegation.md) and is used only
where the profile enables delegation (P23).

**AccessAuthorizationCredential.** The AccessAuthorizationCredential confirms that a provider
approved the holder's request for access to some of its offerings, or that a participant holding
such an approval passed it on to the holder. It is specified in the
[access authorization module](modules/access-authorization.md) and is used only where the profile
enables access authorization (P28) and the provider uses the credential mechanism.

**FederatedCatalogCredential.** The FederatedCatalogCredential confirms that the holder is the
catalogue service of the data space (11.1), operated by the operator appointed under 11.2. It is
used only where a data space operates a catalogue service (P27), and it is subject to the following rules:

- It is issued only to the appointed operator of the catalogue service, and only by an issuer
  trusted for this credential type itself (9.3).
- It grants nothing by itself. A provider lists an offering to the catalogue service only if the
  visibility policy of the offering admits it, either because the offering is open to all members or
  through the `catalogue` constraint (12.2).
- It is also typed MembershipCredential and carries the membership claims of the operator, so that
  it is presented whenever membership is requested.

A credential states a fact about its holder and does not grant access by itself. Access is
determined by the provider's policy (12.2). A DelegationCredential or an AccessAuthorizationCredential
therefore takes effect only where the provider's policy contains the corresponding constraint.

An issuer MUST NOT include a claim in a credential that it has not verified. Values declared only by
the holder, such as an intended purpose of use, are not included in credentials. Delegations and
access authorizations are the only exceptions, as their terms are defined by the delegator, by the
provider or by the participant that passes an access authorization on within its own, and the issuer
verifies that they come from that party.

#### 10.2 Issuers per credential

*Who may issue each credential?*

Credentials are issued as follows:

- The MembershipCredential is issued by the governing authority or by an issuer it has appointed.
- Attribute credentials are issued by the issuers named for them in the profile (P9). For an
  external credential, these are issuers of the framework that defines it.
- A DelegationCredential is issued by an issuer appointed for delegation, and only on a request
  signed by the delegator ([delegation module](modules/delegation.md)).
- An AccessAuthorizationCredential is issued by an issuer appointed for this type, and only on a
  decision of the provider or on a grant passing on an authorization that the same issuer issued
  ([access authorization module](modules/access-authorization.md)).
- The FederatedCatalogCredential is issued by the governing authority or by an issuer it has
  appointed for this type, and only to the appointed operator of the catalogue service.

In all cases, an issuer MUST remain within the scope assigned to it on the trusted issuer list
(9.3).

#### 10.3 Schemas and format

*Which data model, proof format and schemas do credentials use?*

PTF credentials follow the [W3C Verifiable Credentials Data Model 2.0](https://www.w3.org/TR/vc-data-model-2.0/)
and are secured as JWTs according to [VC-JOSE-COSE](https://www.w3.org/TR/vc-jose-cose/), with the header
`typ: vc+jwt` and a key from the issuer's DID document. Credentials issued under Data Model 1.1
before the change remain valid until they expire, and verifiers MUST accept them until then.

Each credential type has a public JSON Schema, a JSON-LD context and an example. The files for the
core credentials are published under [schemas](schemas/README.md), and each profile publishes its
own files alongside them. A credential MUST validate against the schema of its type, which covers
the complete credential including the validity period and the status entry. Core credentials have the
same type name, claims and schema in every data space.

The contexts and the claims of PTF credentials use the namespace `https://w3id.org/psnc/`, which is
shared with the policy vocabulary (12.2). A context MAY be referenced by its URL or embedded in the
credential, provided that it defines the same terms.

**Open:** the registration of the namespace `https://w3id.org/psnc/`.

#### 10.4 Issuance and renewal

*How is a credential issued, renewed and replaced, and how long is it valid?*

Credentials are issued only after admission (3.3). A MembershipCredential is valid for a maximum of
**\<membership validity\>** months, and the profile sets the validity of attribute credentials.

Issuance and renewal require no manual step by the participant. The issuer issues a credential once
the decision on which it is based is recorded, and renews it before it expires. On renewal, the
issuer verifies again that the organisation still exists and that its registered data is unchanged.
Issuance SHOULD use the issuance flow of the Decentralized Claims Protocol.

A credential is never modified after issuance. When the registered data of a participant changes
(3.5), the issuer verifies the change, issues a new credential with the updated claims and MUST
revoke the previous credential (10.6). The holder SHOULD remove the revoked credential from its
wallet. Verifiers reject the revoked credential regardless of whether it has been removed.

#### 10.5 Presentation and verification

*How is a credential presented and verified?*

Membership is proven by the credential and not by a registry lookup. The participant directory
(11.1) supports discovery but is not part of verification.

Credentials are presented using the Decentralized Claims Protocol. A verifier MUST request only the
credentials required by its policy. For each credential received, the verifier MUST check the
signature, the issuer's presence on the trusted issuer list for that type, the validity period, the
revocation status and whether the subject is the presenting party.

Every Dataspace Protocol request, including catalogue, negotiation and transfer requests, MUST be
accompanied by a valid MembershipCredential, issued in this data space or in a recognised data space
(7.1). A verifier MUST also reject a credential whose subject is on the block list (7.3).

#### 10.6 Revocation and suspension

*How is a credential revoked or suspended, and how quickly must verifiers notice?*

Each credential references a status list published by its issuer, using the
[Bitstring Status List](https://www.w3.org/TR/vc-bitstring-status-list/) mechanism. Revocation is
permanent, whereas a suspension can be lifted. Credentials issued under Data Model 1.1 before the
change to 2.0 carry no status entry and cannot be revoked, so they remain valid until they expire.

An issuer MUST update its status list within **\<status update time\>** hours of a decision under 3.6 or 3.7 or of the
withdrawal of a delegation or an access authorization, and within **\<emergency suspension time\>** hours of an emergency suspension. A verifier MUST NOT rely on a
cached status older than **\<status cache age\>** hours.

### 11. Shared services

#### 11.1 Service catalogue

*Which services are operated for the whole data space?*

The following services are operated for the data space as a whole:

| Service | Function | Mandatory |
| --- | --- | --- |
| Issuer service | issues and revokes credentials and publishes status lists | yes |
| Trusted issuer list | as defined in 9.3 | yes |
| Participant directory | lists participants with their DID, name, country and connector endpoint | yes |
| Onboarding portal | handles applications, their review and their status | yes |
| Access requests | receives requests for offerings available on request and grants that pass an access authorization on, and forwards them to the provider or the issuer (12.7) | no (P28) |
| Catalogue | aggregates the offerings whose visibility policy admits it and shows each only to the participants allowed to see it, or to the public where the profile permits a public listing (12.1, P27) | no (P27) |
| Hosting | operates connectors and wallets for hosted participants | no |

A data space MAY operate several instances of a service, for example one onboarding portal per
community. No shared service is located on the path of the exchanged data.

#### 11.2 Operators and administrative access

*Who operates each service, and who has administrative access?*

Each shared service has one named operator, and the list of operators is public. Administrative
access MUST be personal, restricted to named persons and logged. The operator of the issuer service
MUST NOT be able to issue a credential without the recorded decision on which it is based, namely an
admission decision, a delegator's signed request, a provider's decision on an access request or a
checked grant passing an access authorization on.

#### 11.3 Service levels

*What availability is required of each service?*

Availability requirements reflect the role of each service in verification.

| Service | Monthly availability | Rationale |
| --- | --- | --- |
| Status lists, trusted issuer list | **\<verification availability\>**% | required for verification |
| Participant directory, catalogue | **\<discovery availability\>**% | used for discovery only |
| Issuer service, onboarding portal, access requests | **\<onboarding availability\>**% during working hours | not on the transaction path |

Planned maintenance is announced **\<maintenance notice\>** working days in advance. A profile MAY set higher values (P13).

#### 11.4 Continuity

*What happens if an operator stops, and how is a service handed over?*

An operator MUST give **\<operator notice\>** months' notice before discontinuing a service. The governing authority MUST
be able to appoint a new operator, to whom the previous operator hands over all data and
configuration, including the status lists in the case of the issuer service.

If an issuer ceases to operate, the governing authority removes it from the trusted issuer list once
its participants have received new credentials from another issuer. Agreements between participants
do not depend on the continued availability of any shared service.

### 12. Data transaction rules

#### 12.1 Offering description and publication

*How must offerings be described and published?*

Offerings are described in DCAT and published in the provider's own catalogue through the Dataspace
Protocol. Each offering MUST include a title, a description, the provider's DID, a visibility policy
and a contract policy. A profile MAY require a metadata profile, such as DCAT-AP, and specific domain vocabularies (P11).
An offering is identified by the provider's DID together with the identifier of its dataset in the
provider's catalogue.

Each offering has two separate policies (12.2): a visibility policy, which defines who can see the
offering, and a contract policy, which defines who can conclude an agreement for it. In Eclipse EDC,
these are the access policy and the contract policy of a contract definition. A provider chooses
both for each offering. It can, for example, keep an offering visible to all participants
while limiting who can conclude an agreement, or hide it from everyone who may not use it.

Only participants that satisfy the visibility policy of an offering can see it, whether in the
provider's own catalogue or in the catalogue service (11.1), with the sole exception of the public
listing described below. The catalogue service indexes an
offering only if its visibility policy admits the catalogue service. Offerings open to all members
are indexed without further action. A provider that wants a restricted offering listed in the
catalogue service admits it explicitly with the `catalogue` constraint (12.2). The provider
publishes the visibility policy with the offering, so that the catalogue service can evaluate it.

Apart from the public listing, the catalogue service MUST show an indexed offering only to the
participants that satisfy its visibility policy. It authenticates each search with the Decentralized
Claims Protocol and evaluates the visibility policy against the credentials of the participant
searching, using the same constraints as a connector (12.2).

A profile MAY permit the catalogue service to list the offerings open to all members for the public
as well (P27). Anyone can then search these offerings without signing in, whereas a restricted
offering remains visible only to the participants that its visibility policy admits. The public
listing shows the description and the policies of an offering but grants no access, because an
agreement still requires the provider's connector to verify the counterparty's credentials (10.5). In
such a data space every offering open to all members is public, and a provider that wants to keep an
offering from the public restricts its visibility policy.

#### 12.2 Policy vocabulary

*Which policy language applies, and which constraints can a policy use?*

Policies are expressed in ODRL. PTF defines the following constraints, which every connector MUST be
able to evaluate:

| Left operand | Condition |
| --- | --- |
| `membership` | the counterparty holds a valid MembershipCredential of this data space |
| `dataSpace` | the counterparty is a member of one of the given recognised data spaces (7.3) |
| `participant` | the counterparty's DID is, or is not, in a given list |
| `timeInterval` | the current time is before or after a given date |
| `country` | the country stated in the MembershipCredential |
| `memberOf` | the onboarding community stated in the MembershipCredential |
| `assuranceLevel` | the assurance level stated in the MembershipCredential |
| `attribute` | the counterparty holds a given attribute credential |
| `catalogue` | the counterparty is the catalogue service of the data space and holds a valid FederatedCatalogCredential (10.1) |

The `membership` constraint is satisfied by every participant of this data space and is retained so
that the Members policy in 12.3 can be stated explicitly. A policy without a `dataSpace` constraint
admits only participants of this data space (7.3). Where delegation is enabled, the delegation module
adds the `delegatedBy` constraint. Where access authorization is enabled, its module adds the
`authorization` constraint (12.7).

A profile MAY define additional constraints (P10). A connector that receives a constraint it cannot
evaluate MUST refuse the request and MUST NOT ignore the constraint. This requirement applies to
constraints only, while duties and prohibitions that cannot be checked by software (12.3) are
accepted as contract terms.

The left operands use the namespace `https://w3id.org/psnc/policy/v1/`. Constraints that would
evaluate values declared only by the holder, such as an intended purpose of use or a processing
location, are not part of the vocabulary. Such terms are expressed as usage terms (12.3), which the
connector does not evaluate. A purpose stated by the provider in an access authorization is likewise
a usage term, which binds through the authorization rather than through the policy (12.7).

#### 12.3 Standard policies

*Which ready-made policies does the framework provide?*

To spare providers from writing ODRL manually, PTF provides three standard policies:

1. **Members:** any participant of the data space.
2. **Named participants:** only the listed DIDs.
3. **Attribute holders:** only participants holding a given attribute credential.

Usage terms that cannot be checked by software, such as the purpose of use, a prohibition on
redistribution or deletion after use, are expressed in ODRL and are binding as contract terms
(12.4). PTF defines the following standard usage terms, so that providers and consumers read them in
the same way:

| Term | Meaning | ODRL expression |
| --- | --- | --- |
| Purpose | the consumer uses the data only for the stated purpose | a constraint of the permission with the left operand `odrl:purpose` |
| No redistribution | the consumer does not pass the data on to third parties | a prohibition of the action `odrl:distribute` |
| Deletion | the consumer deletes the data by the stated date or after the stated period | a duty with the action `odrl:delete` and a constraint with the left operand `odrl:dateTime` or `odrl:elapsedTime` |

The terms are taken from the ODRL vocabulary rather than defined by PTF. A connector does not
evaluate them and MUST NOT refuse a request because it contains them.

**Open:** the placement of the standard usage terms in a policy so that the reference implementation
carries them through negotiation without evaluating them, to be confirmed by testing.

#### 12.4 Agreements

*What makes an agreement valid and binding?*

Agreements are concluded through Dataspace Protocol contract negotiation. An agreement is valid if
both parties held a valid MembershipCredential at the time of conclusion and the consumer satisfied
the policy of the offering. A concluded agreement constitutes a contract between the two parties
under the terms of the offering's policy and of the accession agreement.

If one party is suspended or excluded, the other party MAY terminate the agreement.

#### 12.5 Delegation

*Can a participant act on behalf of another party?*

Delegation enables a participant to obtain data from a provider on behalf of another party entitled
to that data. It is an optional module that applies only in data spaces whose profile enables it
(P23), and its rules are set out in the [delegation module](modules/delegation.md). Where delegation
is not enabled, a participant acts only on its own behalf.

#### 12.6 Evidence and observability

*What evidence of a transaction is kept, by whom and for how long?*

For each agreement, each party MUST retain the agreement, the policy, the counterparty's DID and the
timestamps of the negotiation and of the start and end of each transfer. This evidence is retained
for at least **\<evidence retention\>** years after the agreement ends, unless the profile specifies a longer period (P13).

In addition, a provider retains its decisions on access requests (12.7), a participant that passes
an access authorization on retains its grants (12.7), a community retains the
instructions its members gave in its platform (3.4), and a provider retains a record of each call
of a service and of each delivery under a subscription (12.8).

There is no central transaction log. In the event of a dispute, each party provides its own evidence
to the governing authority.

#### 12.7 Access authorization

*Can a provider decide on each request who may obtain an offering?*

A provider can make an offering available on request and decide on each request. Its decision takes
effect through one of the mechanisms that the profile permits: offers in the provider's connector
that only the approved consumer can see, an authorization registry that the connector queries, or
an AccessAuthorizationCredential issued to the consumer. Where the provider allows it, the consumer
can pass its authorization on to other participants. This is an optional module that applies only
in data spaces whose profile enables it (P28), and its rules are set out in the
[access authorization module](modules/access-authorization.md). Where it is not enabled, the
contract policy alone decides who can conclude an agreement.

#### 12.8 Delivery and services

*How is data delivered, and how are services and computations offered?*

PTF does not prescribe how data is delivered. Any transfer type of the Dataspace Protocol can be
used, for example retrieval by the consumer or delivery to a destination that the consumer
specifies. In each case, the consumer starts the transfer under an agreement (12.4).

A service is published as an offering in the same way as a dataset. This includes a computation
that runs where the data is held, so that only its result leaves the provider. The consumer's input
and the result pass over a transfer of that offering. The description and the contract terms of the
offering state which operations the consumer may request and what a result may contain. Limits that
apply to individual calls, such as the accepted computations or a minimum level of aggregation in a
result, are enforced by the provider's service, because the connector evaluates the contract policy
when the transfer starts and not on each call.

A transfer can also remain open over a period as a subscription, under which the provider delivers
new data to the destination specified by the consumer whenever it becomes available. The consumer
starts the transfer once, and the provider decides when to deliver. While a subscription is open,
the provider:

- checks before each delivery that the agreement is still in force and that the consumer's
  MembershipCredential, and any access authorization on which the agreement is based, is still
  valid (10.5, 12.7)
- terminates the transfer as soon as one of them ends (3.6, 3.7, 12.7)
- retains a record of each delivery (12.6)

Either party MAY terminate a subscription at any time.

#### 12.9 Data of other rights holders

*Who may offer data over which another party holds the rights?*

A participant normally offers data over which it holds the rights itself. Where another party holds
them, for example a farmer whose data is held by a platform, that party SHOULD be registered as a
participant through its community (3.4), so that it offers its data and concludes agreements in its
own name. The community can operate the member's connector and wallet as its hosting provider (9.5)
and acts on the member's instructions.

Where the rights holder is not a participant, a participant MAY offer the data in its own name only
if it holds the rights holder's authorization to do so. It is liable for holding this authorization
(8.2), retains it as evidence (12.6) and need not disclose it to consumers. The provider identifies
the rights holder itself, and an offering refers to the rights holder at most through a reference
that only the provider can resolve.

### 13. Technical conformance

#### 13.1 Required standards

*Which standards and versions are required?*

| Area | Standard |
| --- | --- |
| Catalogue, negotiation, transfer | [Dataspace Protocol](https://eclipse-dataspace-protocol-base.github.io/DataspaceProtocol/) 2025-1 |
| Credential presentation and issuance | [Decentralized Claims Protocol](https://eclipse-dataspace-dcp.github.io/decentralized-claims-protocol/) 1.0 |
| Identifiers | [W3C DID Core](https://www.w3.org/TR/did-core/), [`did:web`](https://w3c-ccg.github.io/did-method-web/) and the methods permitted by the profile (P24) |
| Credentials | [W3C Verifiable Credentials Data Model 2.0](https://www.w3.org/TR/vc-data-model-2.0/), [VC-JOSE-COSE](https://www.w3.org/TR/vc-jose-cose/) |
| Credential status | [Bitstring Status List](https://www.w3.org/TR/vc-bitstring-status-list/) |
| Policies | ODRL 2.2 |
| Offering metadata | DCAT 3 |

The profile states the versions in force and the date from which a newer version becomes mandatory
(P12).

#### 13.2 Security baseline

*What are the minimum security requirements?*

Each participant and each shared-service operator MUST meet the following baseline:

- TLS 1.2 or later with a publicly trusted certificate on every endpoint
- private keys handled as described in 9.4
- no access to management interfaces without authentication
- security updates applied within **\<security update time\>** days, and critical updates within
  **\<critical update time\>** days
- logs of administrative actions retained for **\<admin log retention\>** months

#### 13.3 Connector requirements

*What must a connector support to take part?*

Any connector that implements the standards in 13.1 and evaluates the constraints in 12.2 is eligible
to take part. PTF does not require a specific product. The reference implementation is the PCSS
connector stack based on Eclipse EDC.

## Adoption

A data space adopts the framework by publishing a profile that sets the parameters of the core.
Section 14 defines what a profile can change and what remains fixed.

### 14. Profiles

#### 14.1 Variable and fixed parts

*What can a profile change, and what is fixed?*

A profile is a concise document that sets the parameters below. It does not add rules of its own
and MUST NOT restate or reword a core rule. The parameters are grouped by topic, and their numbering
is identical in every profile.

##### Governance

| # | Parameter | Core section | Required | Default |
| --- | --- | --- | --- | --- |
| P1 | Data space identifier and name | Glossary | yes | |
| P2 | Governing authority | 2.1 | yes | |
| P3 | Bodies holding the steering, admission and technical functions | 2.2 | yes | |
| P4 | Participant representation channel | 2.3 | yes | |

##### Admission and credentials

| # | Parameter | Core section | Required | Default |
| --- | --- | --- | --- | --- |
| P5 | Additional eligibility criteria | 3.1 | no | none |
| P6 | Assurance level required for each role | 3.2 | yes | |
| P7 | Accepted legal identifiers | 9.1 | no | all listed in 9.1 |
| P8 | Issuers and their scopes, and whether communities may be issuers | 9.2 | yes | |
| P9 | Accepted credentials: for each attribute credential, profile-defined or external, its type, schema, issuers, purpose and maximum validity | 10.1 | no | none |
| P25 | Admission of natural persons who conduct a registered economic activity, and whether only through a community | 3.1 | no | not admitted |
| P26 | Communities appointed to register their members, and the checks the issuer repeats | 3.4 | no | none |

##### Data exchange and technology

| # | Parameter | Core section | Required | Default |
| --- | --- | --- | --- | --- |
| P10 | Additional policy constraints | 12.2 | no | none |
| P11 | Metadata profile and vocabularies | 12.1 | no | DCAT 3 only |
| P12 | Standard versions in force | 13.1 | yes | |
| P13 | Stricter service levels, deadlines and retention periods | 3, 11.3, 12.6 | no | core values |
| P27 | Catalogue service: operated or not, and if operated, whether it lists the offerings open to all members for the public | 11.1, 12.1 | no | not operated |

##### Legal and business

| # | Parameter | Core section | Required | Default |
| --- | --- | --- | --- | --- |
| P14 | Superior rules (an existing rulebook or code of conduct) and which one prevails | 8.1 | no | none |
| P15 | Governing law and liability limits | 8.2 | yes | |
| P16 | Additional applicable regulation | 8.3 | no | none |
| P17 | Party bearing the cost of the shared services | 6.1 | yes | |
| P18 | Fees | 6.2 | no | none |
| P19 | Operation and funding after the founding project | 6.3 | yes | |

##### Federation and options

| # | Parameter | Core section | Required | Default |
| --- | --- | --- | --- | --- |
| P20 | Recognised data spaces, with the recognised issuers and populations | 7.2 | no | none |
| P21 | Evidence from other data spaces accepted for admission | 7.5 | no | none |
| P22 | Use cases of the data space, mapped to the cases in Supported use cases | Supported use cases | no | |
| P23 | Delegation: enabled or not, and if enabled, its issuers and a shorter maximum validity | 12.5 | no | not enabled |
| P24 | Additional DID methods, each meeting the requirements in 9.1 | 9.1 | no | none (`did:web` only) |
| P28 | Access authorization: enabled or not, and if enabled, the permitted mechanisms, the access request service, the issuers of the AccessAuthorizationCredential, whether authorizations may be passed on, and a shorter maximum validity | 12.7 | no | not enabled |

The following elements cannot be changed by a profile: the identity model (9.1), apart from the
additional DID methods a profile may permit (P24), the
MembershipCredential and its meaning (10.1), the verification rules (10.5), the core policy
constraints (12.2) and the participant rights in 3.6 and 3.7. A profile MUST NOT accept another
credential in place of the MembershipCredential, the DelegationCredential or the
AccessAuthorizationCredential (10.1). It MAY turn a
SHOULD into a MUST or tighten a value, but MUST NOT weaken either.

A requirement not covered by any parameter is a change request to the core (2.4) and not a profile
extension. This keeps profiles comparable and enables a participant of one PTF data space to join
another with the same software.

#### 14.2 Profile documents

*Where and in what form is a profile published?*

Each data space publishes its profile based on the [profile template](profiles/template.md) and
states the core version on which it is based. The first published profile is the
[CEADS profile](profiles/ceads.md). Optional modules, currently
[delegation](modules/delegation.md) and [access authorization](modules/access-authorization.md), are
enabled through profile parameters.

## Annex A: open decisions

The following decisions are pending. Most of them are also marked **Open:** in the relevant
section.

| # | Section | Open decision |
| --- | --- | --- |
| 1 | 8.1 | The accession agreement template |
| 2 | 8.2 | Liability limits and governing law |
| 3 | 10.3 | The registration of the namespace `https://w3id.org/psnc/` |
| 4 | 12.3 | The placement of the standard usage terms in a policy, to be confirmed with the reference implementation |

## Annex B: values not yet set

The following values are placeholders that the governing authority has not decided yet. Each
placeholder in the text links to its row in this table. Once a value is decided, it replaces the
placeholder, and a profile can then only set a stricter value (P13).

| Value | Unit | Used in |
| --- | --- | --- |
| \<major change notice\> | days | 2.4 |
| \<admission decision time\> | working days | 3.3 |
| \<change reporting period\> | days | 3.5 |
| \<withdrawal notice\> | days | 3.6 |
| \<remedy period\> | days | 3.7 |
| \<appeal period\> | days | 3.7 |
| \<appointed role review interval\> | months | 4.2 |
| \<risk review interval\> | months | 4.3 |
| \<emergency suspension time\> | hours | 4.3, 10.6 |
| \<incident reporting time\> | hours | 5.1 |
| \<service change notice\> | working days | 5.2 |
| \<reporting interval\> | months | 5.3 |
| \<federation notice time\> | hours | 7.2 |
| \<issuer list refresh interval\> | hours | 9.3 |
| \<key rotation interval\> | months | 9.4 |
| \<membership validity\> | months | 10.4 |
| \<status update time\> | hours | 10.6, [access authorization module](modules/access-authorization.md) |
| \<status cache age\> | hours | 10.6, [access authorization module](modules/access-authorization.md) |
| \<verification availability\> | percent per month | 11.3 |
| \<discovery availability\> | percent per month | 11.3 |
| \<onboarding availability\> | percent per month, during working hours | 11.3 |
| \<maintenance notice\> | working days | 11.3 |
| \<operator notice\> | months | 11.4 |
| \<evidence retention\> | years | 12.6 |
| \<security update time\> | days | 13.2 |
| \<critical update time\> | days | 13.2 |
| \<admin log retention\> | months | 13.2 |
| \<delegation validity\> | months | [delegation module](modules/delegation.md) |
| \<authorization validity\> | months | [access authorization module](modules/access-authorization.md) |
