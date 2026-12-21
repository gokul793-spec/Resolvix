import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import PortalHome from "./PortalHome";
import { AuthProvider } from "./context/AuthContext";
import "./styles.css";

const basePath = "/shop";
const currentPath = window.location.pathname;
const legacyCustomerPaths = [
  "/login",
  "/register",
  "/profile",
  "/conversations",
  "/cart",
  "/favorites",
];
const isLegacyCustomerPath = legacyCustomerPaths.includes(currentPath)
  || currentPath.startsWith("/tickets/")
  || currentPath.startsWith("/product/");

const isCustomerRoute = currentPath === basePath || currentPath.startsWith(`${basePath}/`);
if (isLegacyCustomerPath && !isCustomerRoute) {
  window.location.replace(
    `${basePath}${currentPath}${window.location.search}${window.location.hash}`,
  );
}

const isPortalHome = currentPath === "/" || (!isCustomerRoute && !isLegacyCustomerPath);
ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    {isPortalHome ? (
      <PortalHome />
    ) : (
      <BrowserRouter basename={basePath}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>
    )}
  </React.StrictMode>,
);
