# PTF profile: CEADS

Based on PTF core 0.1. Profile version 0.1. This profile is a proposal and has not yet been agreed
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
members participate. Three models are possible, and this profile permits all of them until CEADS
reaches a decision (open decision 3):

- **Single participant.** The initiative joins as one participant, and its members access CEADS
  through the initiative's own platform. Only the initiative requires PTF credentials, which keeps
  the set-up effort low. All offerings are published in the initiative's name, so it is not visible
  which offering belongs to which member.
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
| P23 | Delegation | Not enabled (default). Delegation is to be enabled once CEADS confirms that its Rulebook and Code of Conduct permit acting on behalf of another party (open decision 6). The central CEADS issuer would then issue delegations, with the default data categories and maximum validity. |
| P24 | Additional DID methods | None (default). |

## Accepted credentials

| Credential | Kind | Schema | Issuers | Purpose | Maximum validity |
| --- | --- | --- | --- | --- | --- |
| `DataSharingInitiativeCredential` | profile-defined | [schema](../schemas/ceads/DataSharingInitiativeCredential.schema.json) | the central CEADS issuer | confirms that the holder is a recognised data sharing initiative | **\<DSI credential validity\>** months |

Further credentials are expected as the use cases develop, for example an attribute for
certification bodies in use case 3. No external credentials are currently accepted.

## Use cases

CEADS comprises eight pilot use cases. The table maps each use case to the interaction patterns in
the core (Supported use cases). The mapping is based on the public use case descriptions and is subject to confirmation
by the use case leads.

| Use case | Interaction patterns |
| --- | --- |
| 1 Sharing farm data for sustainability reporting | 3 cross-community, 4 public-sector |
| 2 Making research data ready for AI | 1 open, 2 restricted |
| 3 Reusing certified data for sustainability certification | 2 restricted, 3 cross-community, 5 delegated |
| 4 Sharing genetic and sensor data to improve animal production | 2 restricted, 3 cross-community |
| 5 Using machinery and sensor data across Europe | 3 cross-community, 5 delegated |
| 6 Sharing data for climate-risk management and insurance | 2 restricted, 4 public-sector |
| 7 Connecting cross-sectoral data for sustainable agrotourism | 1 open, 3 cross-community |
| 8 Tracing climate, nutrition and quality data in the wine chain | 2 restricted, 3 cross-community |

## CEADS terms

| CEADS term | Core term |
| --- | --- |
| Data sharing initiative (DSI) | community |
| CEADS Rulebook, Code of Conduct | superior rules (P14) |
| CEADS services | shared services |

A farmer with a registered agricultural activity can become a participant through its data sharing
initiative (P25, core 3.4), so that its offerings and agreements carry its own identity. Other
farmers take part through a data sharing initiative or another participant. Once delegation is
enabled (P23), that participant acts as the delegator of record when a third party retrieves the
farmer's data. The
farmer's consent is outside the scope of PTF (core, Purpose and scope) and is handled by the participant holding
the data and by the consent services planned by CEADS.

## Open decisions

| # | Parameter | Open decision |
| --- | --- | --- |
| 1 | P2, P19 | The governing body after the end of the project |
| 2 | P3, P4 | The mapping of the PTF functions to the bodies defined in the Rulebook |
| 3 | P8, P26 | Which of the three participation models CEADS permits for data sharing initiatives (see [Participation of data sharing initiatives](#participation-of-data-sharing-initiatives)) |
| 4 | P8 | The issuer of PCSS's own MembershipCredential, as an issuer cannot issue its own (core 1.2) |
| 5 | P15 | Governing law and liability limits |
| 6 | P23 | Whether the CEADS rules permit delegation, and under which conditions |
| 7 | P9 | The maximum validity of the DataSharingInitiativeCredential (\<DSI credential validity\>) |

## Needs the core does not cover

CEADS plans consent and permission services, and a provider may need to verify the existence of
consent before releasing data. As the core treats consent as out of scope (core, Purpose and scope) and defines no
credential for it (core 10.1), this requirement constitutes a change request to the core.

## Sources

This profile is based on the public pages of [ceads.eu](https://ceads.eu/), in particular the
About, How it works and Resources pages and the use case pages. The Rulebook and the Code of Conduct
are referenced there but have not been published, and this profile has therefore not yet been
verified against them.
