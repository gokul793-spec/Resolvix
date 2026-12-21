import { createContext,useContext,useEffect,useState } from "react";
import { onAuthStateChanged,signInWithEmailAndPassword,signOut } from "firebase/auth";
import { auth,firebaseConfigured } from "../firebase";
import { api } from "../api";
const AuthContext=createContext(null);
export function AuthProvider({children}) {
 const [user,setUser]=useState(null); const [loading,setLoading]=useState(true);
 const [role,setRole]=useState(null);
 const [roleError,setRoleError]=useState("");
 useEffect(()=>{
  if(!firebaseConfigured){setLoading(false);return}
  return onAuthStateChanged(auth,async u=>{
   setUser(u);
   setRole(null);
   setRoleError("");
   if(!u){setLoading(false);return}
   setLoading(true);
   try{
    const response=await api.get("/api/admin/me");
    if(!["support_agent","admin"].includes(response.data.role)){
     throw new Error("This account does not have staff access.");
    }
    setRole(response.data.role);
   }catch(err){
    setRoleError(err.response?.data?.detail||err.message||"This account is not authorized for staff access.");
    setRole(null);
   }finally{
    setLoading(false);
   }
  });
 },[]);
 async function login(email,password){if(!firebaseConfigured)throw new Error("Firebase is not configured.");return signInWithEmailAndPassword(auth,email,password)}
 async function logout(){if(firebaseConfigured)await signOut(auth)}
 return <AuthContext.Provider value={{user,loading,role,roleError,login,logout,firebaseConfigured}}>{children}</AuthContext.Provider>
}
export const useAuth=()=>useContext(AuthContext);
