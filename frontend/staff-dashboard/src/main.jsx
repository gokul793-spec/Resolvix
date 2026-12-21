import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { AuthProvider } from "./context/AuthContext";
import "./styles.css";
const basePath = "/staff";
ReactDOM.createRoot(document.getElementById("root")).render(<React.StrictMode><BrowserRouter basename={basePath}><AuthProvider><App/></AuthProvider></BrowserRouter></React.StrictMode>);
