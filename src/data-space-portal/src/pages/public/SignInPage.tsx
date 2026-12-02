import { useNavigate } from "react-router-dom";
import { useAuth, useMock } from "../../auth/authContext";
import { groupUsers, landingFor } from "../../components/navigation";
import { Card, Notice, PageHeader } from "../../components/ui";

export function SignInPage() {
  const { session, signIn } = useAuth();
  const mock = useMock();
  const navigate = useNavigate();

  if (!mock) {
    return (
      <div className="page">
        <PageHeader title="Sign in" />
        <Card>
          <p>People sign in through the identity provider of the data space. The identity of organisations is established through their DIDs and credentials.</p>
          <button className="btn btn-primary" onClick={signIn}>
            Sign in
          </button>
        </Card>
      </div>
    );
  }

  return (
    <div className="page">
      <PageHeader title="Sign in" subtitle="With mock data, sign-in is replaced by choosing one of the users the mock data defines." />
      {session && <Notice>You are signed in as {session.user.name}. Choosing another user switches the session.</Notice>}
      {groupUsers(mock.users).map(([group, users]) => (
        <section key={group}>
          <h2 style={{ margin: "0 0 6px" }}>{group}</h2>
          <ul className="ptf-user-list">
            {users.map((u) => (
              <li key={u.id}>
                <button
                  className={u.id === mock.currentUserId ? "current" : undefined}
                  onClick={() => {
                    mock.switchTo(u.id);
                    navigate(landingFor(u.session));
                  }}
                >
                  <span>{u.label}</span>
                  <span>{u.detail}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
