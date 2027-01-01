import { useSignIn } from "../queries";
import { Button, Notice } from "../ui";
import { SOURCE } from ".";

const PEOPLE = [
  { name: "Ana", job: "Team lead. Can start practice attacks, and close anyone's alert" },
  { name: "Ben", job: "Analyst. Must claim an alert before closing it" },
];

export function SignInAs() {
  const signIn = useSignIn();
  return (
    <main className="narrow">
      <h1>Watchpost</h1>
      <p className="quiet">
        Security alerts for Northlane, a made-up retailer. Rules check sign-ins, role changes and tills, and analysts decide what was real.
      </p>
      <div className="panel stack">
        <h2>Who do you want to be?</h2>
        {PEOPLE.map(({ name, job }, i) => (
          <div key={name} className="stack tight">
            <Button
              primary={i === 0}
              busy={signIn.isPending}
              onClick={() => signIn.mutate({ email: `${name.toLowerCase()}@northlane.test`, password: "" })}
            >
              {`Continue as ${name}`}
            </Button>
            <span className="quiet small">{job}</span>
          </div>
        ))}
        {signIn.error && <Notice error>{signIn.error.message}</Notice>}
      </div>
      <p className="quiet small">
        This demo runs the project's real Python rules in your browser, with invented data. The full system adds Kafka, PostgreSQL, MongoDB
        and Kubernetes: <a href={SOURCE}>see the source code</a>.
      </p>
    </main>
  );
}
