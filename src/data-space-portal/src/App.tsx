import { Outlet, Route, Routes } from "react-router-dom";
import { RequireRole } from "./auth/guards";
import { Layout } from "./components/Layout";
import { ApplicationPage } from "./pages/applicant/ApplicationPage";
import { AuthorityApplicationPage } from "./pages/authority/AuthorityApplicationPage";
import { AuthorityApplicationsPage } from "./pages/authority/AuthorityApplicationsPage";
import { AppealsPage } from "./pages/authority/AppealsPage";
import { AppointmentsPage } from "./pages/authority/AppointmentsPage";
import { AuthorityIncidentsPage } from "./pages/authority/AuthorityIncidentsPage";
import { AuthorityOverviewPage } from "./pages/authority/AuthorityOverviewPage";
import { AuthorityParticipantPage } from "./pages/authority/AuthorityParticipantPage";
import { AuthorityParticipantsPage } from "./pages/authority/AuthorityParticipantsPage";
import { BlockListPage } from "./pages/authority/BlockListPage";
import { RecognisedDataSpacesPage } from "./pages/authority/RecognisedDataSpacesPage";
import { TrustedIssuerListPage } from "./pages/authority/TrustedIssuerListPage";
import { CommunityAccessPage } from "./pages/community/CommunityAccessPage";
import { CommunityInterfacePage } from "./pages/community/CommunityInterfacePage";
import { CommunityMemberPage } from "./pages/community/CommunityMemberPage";
import { CommunityMembersPage } from "./pages/community/CommunityMembersPage";
import { IssuedCredentialsPage } from "./pages/issuer/IssuedCredentialsPage";
import { IssuancePage } from "./pages/issuer/IssuancePage";
import { IssuerRequestsPage } from "./pages/issuer/IssuerRequestsPage";
import { StatusListsPage } from "./pages/issuer/StatusListsPage";
import { VerificationPage } from "./pages/issuer/VerificationPage";
import { VerificationQueuePage } from "./pages/issuer/VerificationQueuePage";
import { ConnectorPage } from "./pages/participant/ConnectorPage";
import { CredentialsPage } from "./pages/participant/CredentialsPage";
import { AccessPage } from "./pages/participant/AccessPage";
import { DelegationsPage } from "./pages/participant/DelegationsPage";
import { IncidentsPage } from "./pages/participant/IncidentsPage";
import { MeasurePage } from "./pages/participant/MeasurePage";
import { ParticipantOverviewPage } from "./pages/participant/ParticipantOverviewPage";
import { RegisteredDataPage } from "./pages/participant/RegisteredDataPage";
import { WithdrawalPage } from "./pages/participant/WithdrawalPage";
import { ApplyPage } from "./pages/public/ApplyPage";
import { CatalogueOfferingPage } from "./pages/public/CatalogueOfferingPage";
import { CataloguePage } from "./pages/public/CataloguePage";
import { ConfirmEmailPage } from "./pages/public/ConfirmEmailPage";
import { DirectoryEntryPage } from "./pages/public/DirectoryEntryPage";
import { DirectoryPage } from "./pages/public/DirectoryPage";
import { HomePage } from "./pages/public/HomePage";
import { NotFoundPage } from "./pages/public/NotFoundPage";
import { RulesPage } from "./pages/public/RulesPage";
import { SignInPage } from "./pages/public/SignInPage";
import { TrustedIssuersPage } from "./pages/public/TrustedIssuersPage";

function Guarded({ roles }: { roles: Parameters<typeof RequireRole>[0]["roles"] }) {
  return (
    <RequireRole roles={roles}>
      <Outlet />
    </RequireRole>
  );
}

function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HomePage />} />
        <Route path="directory" element={<DirectoryPage />} />
        <Route path="directory/:participantId" element={<DirectoryEntryPage />} />
        <Route path="catalogue" element={<CataloguePage />} />
        <Route path="catalogue/:offeringId" element={<CatalogueOfferingPage />} />
        <Route path="trusted-issuers" element={<TrustedIssuersPage />} />
        <Route path="rules" element={<RulesPage />} />
        <Route path="apply" element={<ApplyPage />} />
        <Route path="apply/confirm" element={<ConfirmEmailPage />} />
        <Route path="email-confirmed" element={<ConfirmEmailPage />} />
        <Route path="sign-in" element={<SignInPage />} />

        <Route element={<Guarded roles={["applicant", "participant"]} />}>
          <Route path="application" element={<ApplicationPage />} />
        </Route>

        <Route path="participant" element={<Guarded roles={["participant"]} />}>
          <Route index element={<ParticipantOverviewPage />} />
          <Route path="credentials" element={<CredentialsPage />} />
          <Route path="data" element={<RegisteredDataPage />} />
          <Route path="connector" element={<ConnectorPage />} />
          <Route path="measures/:measureId" element={<MeasurePage />} />
          <Route path="delegations" element={<DelegationsPage />} />
          <Route path="access" element={<AccessPage />} />
          <Route path="incidents" element={<IncidentsPage />} />
          <Route path="withdrawal" element={<WithdrawalPage />} />
        </Route>

        <Route path="community" element={<Guarded roles={["community"]} />}>
          <Route path="members" element={<CommunityMembersPage />} />
          <Route path="members/:applicationId" element={<CommunityMemberPage />} />
          <Route path="access" element={<CommunityAccessPage />} />
          <Route path="interface" element={<CommunityInterfacePage />} />
        </Route>

        <Route path="issuer" element={<Guarded roles={["issuer"]} />}>
          <Route path="verification" element={<VerificationQueuePage />} />
          <Route path="verification/:applicationId" element={<VerificationPage />} />
          <Route path="issuance" element={<IssuancePage />} />
          <Route path="requests" element={<IssuerRequestsPage />} />
          <Route path="credentials" element={<IssuedCredentialsPage />} />
          <Route path="status-lists" element={<StatusListsPage />} />
        </Route>

        <Route path="authority" element={<Guarded roles={["governingAuthority"]} />}>
          <Route index element={<AuthorityOverviewPage />} />
          <Route path="applications" element={<AuthorityApplicationsPage />} />
          <Route path="applications/:applicationId" element={<AuthorityApplicationPage />} />
          <Route path="participants" element={<AuthorityParticipantsPage />} />
          <Route path="participants/:participantId" element={<AuthorityParticipantPage />} />
          <Route path="appeals" element={<AppealsPage />} />
          <Route path="incidents" element={<AuthorityIncidentsPage />} />
          <Route path="appointments" element={<AppointmentsPage />} />
          <Route path="trusted-issuers" element={<TrustedIssuerListPage />} />
          <Route path="block-list" element={<BlockListPage />} />
          <Route path="recognised-data-spaces" element={<RecognisedDataSpacesPage />} />
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

export default App;
