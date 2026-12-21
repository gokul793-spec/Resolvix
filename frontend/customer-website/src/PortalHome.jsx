import { ArrowRight, Headset, ShoppingBag } from "lucide-react";
import "./portal-home.css";

export default function PortalHome() {
  const staffUrl = import.meta.env.DEV
    ? `${window.location.protocol}//${window.location.hostname}:5174/staff/login`
    : "/staff/login";

  return (
    <div className="portal-home">
      <header className="portal-header">
        <a className="portal-brand" href="/" aria-label="Resolvix home">
          <span>R</span>
          <strong>RESOLVIX</strong>
        </a>
        <span className="portal-header-note">Customer care, made clearer.</span>
      </header>

      <main className="portal-main">
        <div className="portal-intro">
          <p className="portal-eyebrow">WELCOME TO RESOLVIX</p>
          <h1>How can we help you today?</h1>
          <p>Choose the space that brings you to the right place.</p>
        </div>

        <div className="portal-choices">
          <a className="portal-choice customer-choice" href="/shop">
            <span className="portal-choice-icon"><ShoppingBag size={23} /></span>
            <span className="portal-choice-copy">
              <span className="portal-choice-label">FOR CUSTOMERS</span>
              <strong>Customer portal</strong>
              <span>Explore ShopSphere, chat with support, and follow your requests.</span>
            </span>
            <ArrowRight className="portal-choice-arrow" size={20} />
          </a>

          <a className="portal-choice staff-choice" href={staffUrl}>
            <span className="portal-choice-icon"><Headset size={23} /></span>
            <span className="portal-choice-copy">
              <span className="portal-choice-label">FOR SUPPORT TEAMS</span>
              <strong>Staff sign in</strong>
              <span>Review customer conversations, tickets, and AI handoffs.</span>
            </span>
            <ArrowRight className="portal-choice-arrow" size={20} />
          </a>
        </div>

        <p className="portal-security-note">
          Staff tools are available only to authorized support agents and administrators.
        </p>
      </main>

      <footer className="portal-footer">
        <span>RESOLVIX · AI-assisted customer support</span>
        <span>ShopSphere customer experience</span>
      </footer>
    </div>
  );
}
