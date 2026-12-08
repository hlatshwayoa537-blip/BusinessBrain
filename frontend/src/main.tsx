import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import NetworkPortal from "./NetworkPortal";
import "./network-portal.css";
import "./styles.css";
const isNetworkPortal = window.location.pathname === "/network" || window.location.hash === "#network-portal";
ReactDOM.createRoot(document.getElementById("root")!).render(<React.StrictMode>{isNetworkPortal ? <NetworkPortal /> : <App />}</React.StrictMode>);
