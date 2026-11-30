import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <div className="min-h-dvh grid place-items-center px-6 text-center">
      <div>
        <p className="eyebrow">404</p>
        <h1 className="display text-5xl mt-2">This page isn't in the wardrobe.</h1>
        <Link to="/" className="mt-6 inline-block text-clay underline underline-offset-4">Back to StyleIQ</Link>
      </div>
    </div>
  );
}
