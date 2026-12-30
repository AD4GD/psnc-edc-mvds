# PTF profile: CEADS

Based on PTF core 0.2. Profile version 0.2. This profile is a proposal and has not yet been agreed
with the CEADS consortium.

## About CEADS

The Common European Agricultural Data Space (CEADS) connects existing data sharing initiatives
instead of replacing them with a central platform. It is a Digital Europe project running from April
2025 to March 2028, with 36 partners in 15 countries, coordinated by ILVO. CEADS has its own
Rulebook and Code of Conduct, neither of which has been published yet. Some CEADS services are
provided centrally, while others can be provided by participants or third parties that meet the
CEADS requirements.

## Participation of data sharing initiatives

As CEADS is a federation, the central decision concerns how data sharing initiatives and their
members participate. This profile proposes registration of members as the standard model, so that
every rights holder that shares data takes part in its own name, joins through the same procedure
(core 3.4) and decides itself on requests for its data (core 12.7). Three models are possible, and
this profile permits all of them until CEADS reaches a decision (open decision 3):

- **Single participant.** The initiative joins as one participant, and its members access CEADS
  through the initiative's own platform. Only the initiative requires PTF credentials, which keeps
  the set-up effort low. All offerings are published in the initiative's name, so it is not visible
  which offering belongs to which member, and the initiative holds the authorization of each member
  whose data it offers (core 12.9).
- **Registration of members.** The initiative is appointed to register its members (P26, core 3.4).
  Members, including farmers (P25), apply and sign the accession agreement in the initiative's
  platform. The initiative submits their applications to the central CEADS issuer, which issues
  each member its own MembershipCredential, and members without their own infrastructure are hosted
  (core 9.5). Each offering and agreement is made in the member's own name.
- **Issuance to members.** The initiative is appointed as an issuer for its own members and issues
  their MembershipCredentials itself. This model gives the same result as registration but requires
  the initiative to operate an issuer.

## Parameters

### Governance

| # | Parameter | Value |
| --- | --- | --- |
| P1 | Data space identifier and name | `ceads`, Common European Agricultural Data Space |
| P2 | Governing authority | The CEADS consortium for the duration of the project, acting through its coordinator. |
| P3 | Governance functions | Steering is performed by the General Assembly of the consortium or by the body named in the Rulebook. The admission and technical functions are yet to be mapped to the bodies of the Rulebook. |
| P4 | Participant representation | The channel defined in the Rulebook. Until it is defined, participants are consulted through their data sharing initiatives. |

### Admission and credentials

| # | Parameter | Value |
| --- | --- | --- |
| P5 | Additional eligibility | Legal entities active in or serving the agri-food sector, including public administrations. |
| P6 | Assurance level per role | Basic for participants. Substantial for data sharing initiatives, issuers, hosting providers and public administrations. |
| P7 | Accepted legal identifiers | VAT number, EORI number, LEI, or national business register number together with its country. For farmers, also the number in the national register of agricultural holdings. |
| P8 | Issuers | PCSS operates the central CEADS issuer under appointment by the consortium and issues all credential types. A data sharing initiative appointed as an issuer may issue MembershipCredentials to its own members only. |
| P9 | Accepted credentials | See [Accepted credentials](#accepted-credentials). |
| P25 | Natural persons | Farmers and other natural persons with a registered agricultural activity, only through a data sharing initiative (core 3.4). |
| P26 | Communities registering members | Data sharing initiatives appointed by the consortium. The central CEADS issuer repeats the lookup of the identifier in the register. |

### Data exchange and technology

| # | Parameter | Value |
| --- | --- | --- |
| P10 | Additional policy constraints | None (default). |
| P11 | Metadata | DCAT-AP, with the vocabularies selected by CEADS. |
| P12 | Standard versions | Dataspace Protocol 2025-1 and Decentralized Claims Protocol 1.0. |
| P13 | Stricter values | None. The deadlines, service levels and retention periods of the core apply (default). |
| P27 | Catalogue service | Operated. Offerings are shown only to the participants their visibility policy admits, with no public listing (open decision 8). |

### Legal and business

| # | Parameter | Value |
| --- | --- | --- |
| P14 | Superior rules | The CEADS Rulebook and Code of Conduct. PTF forms the technical trust layer beneath them, and in case of conflict the Rulebook prevails. |
| P15 | Governing law and liability | To be taken from the Rulebook or the consortium agreement. |
| P16 | Additional regulation | The Code of Conduct applies in addition to core 8.3. |
| P17 | Cost of shared services | Covered by the project for its duration. |
| P18 | Fees | None during the project (default). |
| P19 | After the project | Not yet decided, pending the CEADS business model work. |

### Federation and options

| # | Parameter | Value |
| --- | --- | --- |
| P20 | Recognised data spaces | None (default). |
| P21 | Evidence from other data spaces | None (default). |
| P22 | Use cases | See [Use cases](#use-cases). |
| P23 | Delegation | Not enabled (default). No CEADS scenario requires a consumer to obtain data on behalf of another party, as rights holders take part through registration (core 3.4) or through a provider that holds their authorization (core 12.9). Delegation can be enabled through this parameter if a scenario requires it and the CEADS rules permit it (open decision 6). |
| P24 | Additional DID methods | None (default). |
| P28 | Access authorization | Enabled. Providers may use the policy, registry or credential mechanism, so that data sharing initiatives can keep their existing permission systems, and authorizations may be passed on. The Data Space Hub operated by PCSS receives access requests and grants, and the central CEADS issuer issues the AccessAuthorizationCredentials with the default maximum validity. |

## Accepted credentials

| Credential | Kind | Schema | Issuers | Purpose | Maximum validity |
| --- | --- | --- | --- | --- | --- |
| `DataSharingInitiativeCredential` | profile-defined | [schema](../schemas/ceads/DataSharingInitiativeCredential.schema.json) | the central CEADS issuer | confirms that the holder is a recognised data sharing initiative | **\<DSI credential validity\>** months |

Further credentials are expected as the use cases develop, for example an attribute for
certification bodies in use case 3. No external credentials are currently accepted.

## Use cases

CEADS describes each exchange by an interaction profile of its reference architecture and maps its
pilot and lighthouse scenarios to these profiles itself. The table maps each interaction profile to
the cases in the core (Supported use cases).

| Interaction profile | Who may obtain the data | How the data moves |
| --- | --- | --- |
| IP-01 Open publication | any participant: Members policy (core 12.3) | retrieval by the consumer (core 12.8) |
| IP-02 Attribute restricted access | a verified attribute or a given identity (core 12.2, 12.3) | retrieval by the consumer (core 12.8) |
| IP-03 Request and approval access | the provider's decision on each request (core 12.7, P28) | retrieval by the consumer (core 12.8) |
| IP-04 Provider initiated transfer | a verified attribute, or the provider's decision on a request | a subscription: the consumer subscribes once and the provider delivers whenever new data becomes available (core 12.8) |
| IP-05 Service invocation with derived return | a verified attribute, or the provider's decision on a request | a service returning a derived result (core 12.8) |
| IP-06 Computation in place | a verified attribute, or the provider's decision on a request | a computation where the data is held (core 12.8) |

CEADS also states for each scenario on whose behalf the data is provided. A rights holder registered
through its data sharing initiative provides its data in its own right (core 3.4). Where the rights
holder is not a participant, the provider holds its authorization (core 12.9).

## CEADS terms

| CEADS term | Core term |
| --- | --- |
| Data sharing initiative (DSI) | community |
| CEADS Rulebook, Code of Conduct | superior rules (P14) |
| CEADS services | shared services |
| Data rights holder (DRH) | rights holder |
| Data product provider, data product consumer | participants in the role of provider and consumer |
| Interaction profile (IP-01 to IP-06) | a combination of cases in core Supported use cases (P22), not a PTF profile |
| Visibility policy | visibility policy (in EDC, the access policy) |
| Access policy | contract policy (in EDC, the contract policy) |

A farmer with a registered agricultural activity can become a participant through its data sharing
initiative (P25, core 3.4), so that its offerings and agreements carry its own identity. Other
farmers take part through a data sharing initiative or another participant, which offers their data
in its own name and holds their authorization (core 12.9).

## Consent and permissions

CEADS plans consent and permission services. In PTF, the permission of a rights holder takes one of
the following forms:

| Permission | Form in PTF |
| --- | --- |
| A rights holder registered as a participant approves an individual request for its data (A3) | an access authorization (core 12.7) |
| A rights holder that is not a participant permits a provider to offer its data, for one transaction (R1) or for a class of transactions (R2) | the rights holder's authorization, which the provider holds, retains as evidence and need not disclose (core 12.9) |
| A natural person consents to the processing of personal data under data protection law | outside the scope of PTF, and the responsibility of the participant that processes the data (core, Purpose and scope) |

The consent and permission services planned by CEADS can be built on these mechanisms without a
change to the core. This mapping is to be confirmed with CEADS.

## Questions of the CEADS reference model

The CEADS reference model leaves several questions open. This profile answers them as follows:

| Question | Answer |
| --- | --- |
| Rights in a derived result | They are set by the agreements. The contract terms state what a consumer may do with results derived from the data (core 12.3, 12.4), and the agreement between a rights holder and a data sharing initiative states whether the initiative may offer results derived from the rights holder's data (core 3.4). |
| Attribution of aggregated data | The participant that aggregates the data obtains the data of each rights holder through an agreement with that rights holder and offers the aggregate in its own name, as far as the agreements permit (core 3.4). |
| Who decides under A3 | The provider decides. A rights holder registered as a participant provides its own data and therefore decides itself. Otherwise, the providing organisation decides under the authorization it holds from the rights holder (core 12.7, 12.9). |
| Withdrawal of a permission | The provider checks the current status of an access authorization at every negotiation and at the start of every transfer. A withdrawal ends the agreements based on the authorization at once and terminates the transfers that are still running ([access authorization module](../modules/access-authorization.md#limits)). |
| Identification of the rights holder | A rights holder registered as a participant is identified as the provider. Otherwise, an offering refers to the rights holder at most through a reference that only the provider can resolve (core 12.9). |
| Repeated and continuous exchange | A subscription, which the consumer starts once and under which the provider delivers whenever new data becomes available (core 12.8). |

## Open decisions

| # | Parameter | Open decision |
| --- | --- | --- |
| 1 | P2, P19 | The governing body after the end of the project |
| 2 | P3, P4 | The mapping of the PTF functions to the bodies defined in the Rulebook |
| 3 | P8, P26 | Whether CEADS accepts registration of members as the standard participation model, and which of the other two models it permits (see [Participation of data sharing initiatives](#participation-of-data-sharing-initiatives)) |
| 4 | P8 | The issuer of PCSS's own MembershipCredential, as an issuer cannot issue its own (core 1.2) |
| 5 | P15 | Governing law and liability limits, including the liability of farmers registered through a data sharing initiative |
| 6 | P23 | Whether a CEADS scenario requires a consumer to obtain data on behalf of another party that the provider must know, and whether the CEADS rules permit it |
| 7 | P9 | The maximum validity of the DataSharingInitiativeCredential (\<DSI credential validity\>) |
| 8 | P27 | Whether the catalogue lists the offerings open to all members for the public |

## Needs the core does not cover

None. The consent and permission services planned by CEADS are covered as described in
[Consent and permissions](#consent-and-permissions).

## Sources

This profile is based on the public pages of [ceads.eu](https://ceads.eu/), in particular the
About, How it works and Resources pages and the use case pages. The Rulebook and the Code of Conduct
are referenced there but have not been published, and this profile has therefore not yet been
verified against them. The interaction profiles and the questions of the CEADS reference model are
taken from working documents of CEADS work package 2, which have not been published either.
