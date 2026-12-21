import { createContext, useContext, useEffect, useState } from "react";
import {
  onAuthStateChanged,
  signInWithEmailAndPassword,
  createUserWithEmailAndPassword,
  signOut,
  updateProfile,
} from "firebase/auth";

import { api } from "../api";
import { auth, firebaseConfigured } from "../firebase";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [role, setRole] = useState(null);
  const [roleError, setRoleError] = useState("");

  useEffect(() => {
    if (!firebaseConfigured || !auth) {
      setLoading(false);
      return;
    }

    let requestId = 0;
    const unsubscribe = onAuthStateChanged(
      auth,
      (currentUser) => {
        const currentRequestId = ++requestId;
        setUser(currentUser);
        setRole(null);
        setRoleError("");

        if (!currentUser) {
          setLoading(false);
          return;
        }

        setLoading(true);
        api.get("/api/customers/me")
          .then((response) => {
            if (currentRequestId !== requestId) return;
            if (response.data.role !== "customer") {
              setRoleError("A customer account is required to use the customer portal.");
              return;
            }
            setRole(response.data.role);
          })
          .catch((error) => {
            if (currentRequestId === requestId) {
              setRoleError(error.response?.data?.detail || "Customer access could not be verified.");
            }
          })
          .finally(() => {
            if (currentRequestId === requestId) setLoading(false);
          });
      },
      (error) => {
        setUser(null);
        setRole(null);
        setRoleError(error.message || "Authentication state could not be verified.");
        setLoading(false);
      },
    );

    return () => {
      requestId += 1;
      unsubscribe();
    };
  }, []);

  async function login(email, password) {
    if (!firebaseConfigured || !auth) {
      throw new Error("Firebase is not configured.");
    }
    return signInWithEmailAndPassword(auth, email, password);
  }

  async function register(name, email, password) {
    if (!firebaseConfigured || !auth) {
      throw new Error("Firebase is not configured.");
    }
    const result = await createUserWithEmailAndPassword(auth, email, password);
    await updateProfile(result.user, { displayName: name });
    return result;
  }

  async function logout() {
    if (auth) await signOut(auth);
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        role,
        roleError,
        login,
        register,
        logout,
        firebaseConfigured,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
