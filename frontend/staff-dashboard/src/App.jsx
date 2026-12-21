import { useEffect,useState } from "react";
import { Navigate,Route,Routes,useNavigate,useParams,useLocation } from "react-router-dom";
import { LayoutDashboard,Ticket,Users,MessagesSquare,Settings,Search,ChevronDown,LogOut,Bell,Menu,AlertTriangle,CheckCircle2,Clock3 } from "lucide-react";
import { api } from "./api";
import { useAuth } from "./context/AuthContext";

function Protected({children}) {
 const {user,loading,role,roleError,firebaseConfigured}=useAuth();
 if(loading)return <div className="staff-loading">Verifying staff access...</div>;
 if(!firebaseConfigured||!user||!role)return <Navigate to="/login" replace state={{roleError:roleError||"Staff authentication is required."}} />;
 return children;
}

function Login(){const {login,roleError}=useAuth();const navigate=useNavigate();const location=useLocation();const [email,setEmail]=useState("");const [password,setPassword]=useState("");const [error,setError]=useState(location.state?.roleError||roleError||"");const portalHomeUrl=import.meta.env.DEV?`${window.location.protocol}//${window.location.hostname}:5173/`:"/";
async function submit(e){e.preventDefault();try{await login(email,password);navigate("/")}catch(err){setError(err.message||"Login failed")}}
return <div className="login-layout"><aside><div className="login-brand">R<span>RESOLVIX</span></div><div><p>OPERATIONS PLATFORM</p><h1>Customer support,<br/>under control.</h1></div><small>Secure staff workspace</small></aside><main><form onSubmit={submit}><p className="eyebrow">STAFF ACCESS</p><h2>Sign in to Resolvix</h2><label>Email address<input type="email" required value={email} onChange={e=>setEmail(e.target.value)} /></label><label>Password<input type="password" required value={password} onChange={e=>setPassword(e.target.value)} /></label>{error&&<div className="form-error">{error}</div>}<button className="staff-primary" type="submit">Continue</button><a className="portal-back-link" href={portalHomeUrl}>Back to portal selection</a></form></main></div>}

function Shell(){const {user,role,logout}=useAuth();const navigate=useNavigate();const location=useLocation();const [menu,setMenu]=useState(false);
const items=[["/","Overview",LayoutDashboard],["/tickets","Tickets",Ticket],["/customers","Customers",Users],["/conversations","Conversations",MessagesSquare],...(role==="admin"?[["/settings","AI settings",Settings]]:[])];
return <div className="staff-shell"><aside className="sidebar"><button className="staff-brand" onClick={()=>navigate("/")}><b>R</b><span>RESOLVIX</span></button><nav>{items.map(([path,label,Icon])=>{const active=location.pathname===path||(path!=="/"&&location.pathname.startsWith(path));return <button key={path} className={active?"active":""} onClick={()=>navigate(path)}><Icon size={18}/><span>{label}</span></button>})}</nav><div className="staff-user"><div className="staff-avatar">{(user?.email||"S").slice(0,1).toUpperCase()}</div><div><strong>Staff account</strong><span>{user?.email}</span></div><button onClick={async()=>{await logout();navigate("/login")}}><LogOut size={16}/></button></div></aside><main className="staff-main"><header className="staff-top"><button className="mobile-menu" onClick={()=>setMenu(v=>!v)}><Menu/></button><div><strong>Operations</strong><span>Support workspace</span></div><button className="notify" onClick={()=>navigate("/conversations")} title="Open conversations"><Bell size={18}/><i></i></button></header>{menu&&<div className="mobile-nav">{items.map(([path,label])=><button key={path} onClick={()=>{navigate(path);setMenu(false)}}>{label}</button>)}</div>}<div className="staff-content"><Routes><Route path="/" element={<Dashboard/>}/><Route path="/tickets" element={<Tickets/>}/><Route path="/tickets/:id" element={<TicketDetail/>}/><Route path="/customers" element={<Customers/>}/><Route path="/customers/:id" element={<CustomerDetail/>}/><Route path="/conversations" element={<Conversations/>}/><Route path="/settings" element={role==="admin"?<SettingsPage/>:<Navigate to="/" replace/>}/></Routes></div></main></div>}

function Dashboard(){
 const [stats,setStats]=useState(null);
 const [activity,setActivity]=useState([]);
 const [analytics,setAnalytics]=useState(null);
 const [error,setError]=useState("");
 const [refresh,setRefresh]=useState(0);
 useEffect(()=>{
  let active=true;
  setError("");
  Promise.all([
   api.get("/api/admin/dashboard/stats"),
   api.get("/api/admin/dashboard/activity"),
   api.get("/api/admin/dashboard/analytics")
  ]).then(([s,a,g])=>{
   if(!active)return;
   setStats(s.data);
   setActivity(a.data.items||[]);
   setAnalytics(g.data);
  }).catch(()=>{
   if(active)setError("Dashboard data could not be loaded. Check the backend connection and retry.");
  });
  return()=>{active=false};
 },[refresh]);
 return <><div className="page-title"><div><p>WORKSPACE OVERVIEW</p><h1>Support analytics</h1></div></div>{error?<div className="staff-load-error">{error}<button className="secondary" onClick={()=>setRefresh(value=>value+1)}>Try again</button></div>:!stats?<div className="staff-empty">Loading operational data...</div>:<><div className="kpi-grid"><Kpi label="Total tickets" value={stats.total} icon={Ticket}/><Kpi label="Open" value={stats.open} icon={AlertTriangle} tone="orange"/><Kpi label="Pending" value={stats.pending} icon={Clock3} tone="blue"/><Kpi label="Resolved" value={stats.resolved} icon={CheckCircle2} tone="green"/><Kpi label="High priority" value={stats.high_priority} icon={AlertTriangle} tone="red"/><Kpi label="Created today" value={stats.created_today} icon={Ticket} tone="slate"/></div><div className="analytics-grid"><Panel title="Ticket status"><Distribution data={analytics?.status_distribution}/></Panel><Panel title="Priority distribution"><Distribution data={analytics?.priority_distribution}/></Panel></div><Panel title="Ticket volume · last 7 days"><VolumeChart data={analytics?.ticket_volume}/></Panel><AiQualityPanel/><Panel title="Recent tickets"><ActivityTable rows={activity}/></Panel></>}</>;
}
function AiQualityPanel(){
 const [data,setData]=useState(null);
 const [error,setError]=useState("");
 useEffect(()=>{let active=true;api.get("/api/admin/ai/quality").then(response=>{if(active)setData(response.data)}).catch(()=>{if(active)setError("AI quality metrics could not be loaded.")});return()=>{active=false}},[]);
 return <Panel title="AI quality & customer feedback">{error?<div className="chart-empty">{error}</div>:!data?<div className="chart-empty">Loading AI quality metrics...</div>:<div className="ai-quality">{[
  ["AI responses",data.ai_responses],
  ["Avg. response time",data.average_latency_ms==null?"—":`${data.average_latency_ms} ms`],
  ["Escalations",data.escalations],
  ["Unavailable",data.unavailable],
  ["Ticket recommendations",data.ticket_recommendations],
  ["With policy sources",data.responses_with_policy_sources],
  ["Helpful",data.helpful],
  ["Not helpful",data.not_helpful],
 ].map(([label,value])=><div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>}</Panel>;
}
function Kpi({label,value,icon:Icon,tone="green"}){return <div className="kpi"><div className={`kpi-icon ${tone}`}><Icon size={18}/></div><div><span>{label}</span><strong>{value}</strong></div></div>}
function Panel({title,children,action}){return <section className="panel"><div className="panel-head"><h2>{title}</h2>{action}</div>{children}</section>}
function Distribution({data=[]}){if(!data.length)return <div className="chart-empty">No data to display</div>;const max=Math.max(...data.map(d=>d.value),1);return <div className="bars">{data.map(d=><div className="bar-row" key={d.name}><span>{d.name}</span><div><i style={{width:`${d.value/max*100}%`}}></i></div><b>{d.value}</b></div>)}</div>}
function VolumeChart({data=[]}){if(!data.length)return <div className="chart-empty">No ticket volume data</div>;const max=Math.max(...data.map(day=>day.value),1);return <div className="volume-chart" role="img" aria-label="Tickets created during the last seven days">{data.map(day=><div className="volume-day" key={day.date}><strong>{day.value}</strong><div className="volume-track"><i style={{height:`${day.value?Math.max(day.value/max*100,6):0}%`}}/></div><span>{day.label}</span></div>)}</div>}
function ActivityTable({rows=[]}){const navigate=useNavigate();if(!rows.length)return <div className="chart-empty">No recent ticket activity</div>;return <div className="table-wrap"><table><thead><tr><th>Ticket</th><th>Customer</th><th>Category</th><th>Priority</th><th>Status</th><th>Updated</th></tr></thead><tbody>{rows.map(r=><tr key={r.ticket_id} onClick={()=>navigate(`/tickets/${r.ticket_id}`)}><td><strong>#{r.ticket_id.slice(0,8)}</strong><span>{r.subject}</span></td><td>{r.customer_id?.slice(0,8)}</td><td>{r.category}</td><td><span className={`pill priority-${r.priority?.toLowerCase()||"medium"}`}>{r.priority}</span></td><td><span className={`pill status-${r.status?.toLowerCase().replace(" ","-")||"open"}`}>{r.status}</span></td><td>{r.updated_at?.slice(0,10)||"—"}</td></tr>)}</tbody></table></div>}

function Tickets(){
 const [tickets,setTickets]=useState([]);const [search,setSearch]=useState("");const [status,setStatus]=useState("");const [priority,setPriority]=useState("");const [loading,setLoading]=useState(true);const [error,setError]=useState("");const navigate=useNavigate();
 useEffect(()=>{let active=true;api.get("/api/admin/tickets").then(r=>{if(active)setTickets(r.data.items||[])}).catch(()=>{if(active)setError("Tickets could not be loaded.")}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[]);
 const filtered=tickets.filter(t=>(!search||`${t.subject} ${t.ticket_id} ${t.customer_id}`.toLowerCase().includes(search.toLowerCase()))&&(!status||t.status===status)&&(!priority||t.priority===priority));
 return <><div className="page-title"><div><p>SUPPORT OPERATIONS</p><h1>Tickets</h1></div></div><Panel title={loading?"Loading tickets...":`${filtered.length} tickets`}><div className="filters"><label><Search size={15}/><input placeholder="Search tickets" value={search} onChange={e=>setSearch(e.target.value)} /></label><select value={status} onChange={e=>setStatus(e.target.value)}><option value="">All statuses</option>{["Open","In Progress","Pending","Resolved","Closed","Escalated"].map(v=><option key={v}>{v}</option>)}</select><select value={priority} onChange={e=>setPriority(e.target.value)}><option value="">All priorities</option>{["Low","Medium","High","Critical"].map(v=><option key={v}>{v}</option>)}</select></div>{error?<div className="staff-load-error">{error}</div>:loading?<div className="chart-empty">Loading tickets...</div>:filtered.length?<div className="table-wrap"><table><thead><tr><th>Ticket</th><th>Customer</th><th>Category</th><th>Priority</th><th>Status</th><th>Assigned</th><th>Updated</th></tr></thead><tbody>{filtered.map(t=><tr key={t.ticket_id} onClick={()=>navigate(`/tickets/${t.ticket_id}`)}><td><strong>#{t.ticket_id.slice(0,8)}</strong><span>{t.subject}</span></td><td>{t.customer_id?.slice(0,8)}</td><td>{t.category}</td><td><span className={`pill priority-${t.priority?.toLowerCase()||"medium"}`}>{t.priority}</span></td><td><span className={`pill status-${t.status?.toLowerCase().replace(" ","-")||"open"}`}>{t.status}</span></td><td>{t.assigned_to?.slice(0,8)||"Unassigned"}</td><td>{t.updated_at?.slice(0,10)||"—"}</td></tr>)}</tbody></table></div>:<div className="chart-empty">No tickets match these filters</div>}</Panel></>
}

function TicketDetail(){
 const {id}=useParams();
 const [ticket,setTicket]=useState(null);
 const [notes,setNotes]=useState([]);
 const [note,setNote]=useState("");
 const [message,setMessage]=useState("");
 const [error,setError]=useState("");
 const [loading,setLoading]=useState(true);
 useEffect(()=>{
  let active=true;
  Promise.all([
   api.get(`/api/tickets/${id}`),
   api.get(`/api/admin/tickets/${id}/notes`)
  ]).then(([ticketResponse,notesResponse])=>{
   if(!active)return;
   setTicket(ticketResponse.data);
   setNotes(notesResponse.data.items||[]);
  }).catch(()=>{
   if(active)setError("Ticket details could not be loaded.");
  }).finally(()=>{
   if(active)setLoading(false);
  });
  return()=>{active=false};
 },[id]);
 async function update(patch){
  try{
   const r=await api.patch(`/api/admin/tickets/${id}`,patch);
   setTicket(r.data);
   setMessage("Ticket updated");
   setError("");
  }catch(err){
   setMessage(err.response?.data?.detail||"Ticket update failed. Please try again.");
  }
 }
 async function addNote(e){
  e.preventDefault();
  if(!note.trim())return;
  try{
   const response=await api.post(`/api/admin/tickets/${id}/notes`,{note:note.trim()});
   setNotes(current=>[...current,response.data].sort((a,b)=>a.created_at.localeCompare(b.created_at)));
   setNote("");
   setMessage("Internal note added");
   setError("");
  }catch(err){
   setMessage(err.response?.data?.detail||"Could not add the internal note.");
  }
 }
 if(loading)return <div className="staff-empty">Loading ticket...</div>;
 if(error||!ticket)return <div className="staff-load-error">{error||"Ticket not found."}</div>;
 return <><div className="page-title detail-title"><div><p>TICKET #{ticket.ticket_id?.slice(0,8)}</p><h1>{ticket.subject}</h1></div><button className="staff-primary" onClick={()=>update({status:"Resolved"})}>Mark resolved</button></div>{message&&<div className="action-message">{message}</div>}<div className="ticket-layout"><section className="panel"><div className="ticket-description"><h2>Complaint</h2><p>{ticket.description}</p>{ticket.ai_summary&&<><h2>AI summary</h2><p>{ticket.ai_summary}</p></>}</div><form className="note-form" onSubmit={addNote}><h2>Internal note</h2><textarea value={note} onChange={e=>setNote(e.target.value)} placeholder="Add a private note for the support team"/><button className="secondary" type="submit" disabled={!note.trim()}>Add note</button></form>{notes.length>0&&<div className="ticket-notes"><h2>Internal notes · {notes.length}</h2>{notes.map(item=><article key={item.note_id}><p>{item.note}</p><time>{item.created_at?.replace("T"," ").slice(0,16)}</time></article>)}</div>}</section><aside className="panel ticket-properties"><h2>Properties</h2><label>Status<select value={ticket.status||"Open"} onChange={e=>update({status:e.target.value})}>{["Open","In Progress","Pending","Resolved","Closed","Escalated"].map(v=><option key={v}>{v}</option>)}</select></label><label>Priority<select value={ticket.priority||"Medium"} onChange={e=>update({priority:e.target.value})}>{["Low","Medium","High","Critical"].map(v=><option key={v}>{v}</option>)}</select></label><label>Customer<input readOnly value={ticket.customer_id||""}/></label><label>Assigned agent<input value={ticket.assigned_to||""} onChange={e=>setTicket({...ticket,assigned_to:e.target.value})} onBlur={()=>update({assigned_to:ticket.assigned_to})}/></label></aside></div></>
}

function Customers(){const [customers,setCustomers]=useState([]);const [loading,setLoading]=useState(true);const [error,setError]=useState("");const navigate=useNavigate();useEffect(()=>{let active=true;api.get("/api/admin/customers").then(r=>{if(active)setCustomers(r.data.items||[])}).catch(()=>{if(active)setError("Customer records could not be loaded.")}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[]);
return <><div className="page-title"><div><p>CUSTOMER DIRECTORY</p><h1>Customers</h1></div></div><Panel title={loading?"Loading customers...":`${customers.length} customers`}>{error?<div className="staff-load-error">{error}</div>:loading?<div className="chart-empty">Loading customer records...</div>:customers.length?<div className="table-wrap"><table><thead><tr><th>Customer</th><th>Email</th><th>Registered</th><th>Total tickets</th><th>Open</th><th>Resolved</th></tr></thead><tbody>{customers.map(c=><tr key={c.uid} onClick={()=>navigate(`/customers/${c.uid}`)}><td><strong>{c.name||"Customer"}</strong><span>#{c.uid.slice(0,8)}</span></td><td>{c.email||"—"}</td><td>{c.created_at?.slice(0,10)||"—"}</td><td>{c.ticket_count||0}</td><td>{c.open_tickets||0}</td><td>{c.resolved_tickets||0}</td></tr>)}</tbody></table></div>:<div className="chart-empty">No customer records found</div>}</Panel></>
}

function CustomerDetail(){const {id}=useParams();const [data,setData]=useState(null);const [loading,setLoading]=useState(true);const [error,setError]=useState("");useEffect(()=>{let active=true;api.get(`/api/admin/customers/${id}`).then(r=>{if(active)setData(r.data)}).catch(()=>{if(active)setError("Customer details could not be loaded.")}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[id]);if(loading)return <div className="staff-empty">Loading customer...</div>;if(error||!data)return <div className="staff-load-error">{error||"Customer not found."}</div>;return <><div className="page-title"><div><p>CUSTOMER PROFILE</p><h1>{data.customer.name||"Customer"}</h1></div></div><div className="customer-layout"><Panel title="Customer details"><div className="detail-lines"><div><span>Email</span><strong>{data.customer.email||"—"}</strong></div><div><span>Customer ID</span><strong>{id}</strong></div></div></Panel><Panel title={`Support history · ${data.tickets.length}`}><ActivityTable rows={data.tickets}/></Panel></div></>}

function Conversations(){
 const [conversations,setConversations]=useState([]);
 const [selected,setSelected]=useState(null);
 const [detail,setDetail]=useState(null);
 const [listError,setListError]=useState("");
 const [detailError,setDetailError]=useState("");
 const aiTriage=detail?.messages?.slice().reverse().find(message=>message.sender==="assistant"&&message.intent);
 useEffect(()=>{let active=true;api.get("/api/admin/conversations").then(r=>{if(active)setConversations(r.data.items||[])}).catch(()=>{if(active)setListError("Conversations could not be loaded.")});return()=>{active=false}},[]);
 async function openConversation(conversation){
  setSelected(conversation.conversation_id);
  setDetailError("");
  try{
   const r=await api.get(`/api/admin/conversations/${conversation.conversation_id}`);
   setDetail(r.data);
  }catch{
   setDetail(null);
   setDetailError("This conversation could not be loaded.");
  }
 }
 return (
  <>
   <div className="page-title"><div><p>CUSTOMER COMMUNICATIONS</p><h1>Conversations</h1></div></div>
   <div className="conversation-layout">
    <Panel title={`${conversations.length} conversations`}>
     {listError?<div className="staff-load-error">{listError}</div>:conversations.length?<div className="conversation-list">{conversations.map(conversation=><button key={conversation.conversation_id} className={selected===conversation.conversation_id?"active":""} onClick={()=>openConversation(conversation)}><strong>#{conversation.conversation_id.slice(0,8)}</strong><span>{conversation.customer_id?.slice(0,8)}</span><small>{conversation.message_count||0} messages</small></button>)}</div>:<div className="chart-empty">No conversations found</div>}
    </Panel>
    <Panel title="Conversation detail">
     {detailError?<div className="staff-load-error">{detailError}</div>:!detail?<div className="chart-empty">Select a conversation to inspect messages.</div>:<>
      <div className="conversation-meta">
       <span><b>Customer</b> {detail.conversation?.customer_id}</span>
       {detail.tickets?.map(ticket=><span key={ticket.ticket_id}><b>Ticket</b> #{ticket.ticket_id.slice(0,8)} · {ticket.status}</span>)}
      </div>
      {aiTriage&&<div className="ai-triage">
       <strong>AI case summary · verify before acting</strong>
       {aiTriage.issue_summary&&<p><b>Issue:</b> {aiTriage.issue_summary}</p>}
       {aiTriage.requested_outcome&&<p><b>Requested outcome:</b> {aiTriage.requested_outcome}</p>}
       <p><b>Intent:</b> {aiTriage.intent} · <b>Category:</b> {aiTriage.category||"—"} · <b>Priority:</b> {aiTriage.priority||"—"}</p>
       <p><b>Confidence:</b> {typeof aiTriage.confidence==="number"?`${Math.round(aiTriage.confidence*100)}%`:"—"} · <b>Order lookup:</b> {aiTriage.order_lookup_status||"not requested"}</p>
       {aiTriage.needs_escalation&&<p><b>Handoff reasons:</b> {(aiTriage.escalation_reasons||[]).join("; ")||"Human review recommended"}</p>}
       {aiTriage.source_details?.length>0&&<p><b>Policy evidence:</b> {aiTriage.source_details.map(source=>`${source.document_name} · ${source.version||"unversioned"} (${source.approval_status||"unverified"})`).join("; ")}</p>}
       {aiTriage.agent_activity?.length>0&&<details className="ai-agent-activity">
        <summary>Agent actions and checks</summary>
        <ol>{aiTriage.agent_activity.map((step,index)=><li className={`agent-step ${step.status}`} key={`${step.step}-${index}`}><b>{step.title}</b><span>{step.detail}</span></li>)}</ol>
       </details>}
      </div>}
      <div className="conversation-messages">{detail.messages.map(message=><div key={message.message_id} className={`conversation-message ${message.sender}`}><div><strong>{message.sender==="customer"?"Customer":"AI Assistant"}</strong><p>{message.message}</p>{message.sources?.length>0&&<small>Sources: {message.sources.join(", ")}</small>}<time>{message.timestamp?.replace("T"," ").slice(0,16)||""}</time></div></div>)}</div>
     </>}
    </Panel>
   </div>
  </>
 );
}

function SettingsPage() {
 const [settings,setSettings]=useState(null);
 const [message,setMessage]=useState("");
 const [loadError,setLoadError]=useState("");
 useEffect(()=>{api.get("/api/admin/settings").then(r=>setSettings(r.data)).catch(err=>setLoadError(err.response?.data?.detail||"AI settings could not be loaded."))},[]);
 async function update(key){
  try {
   const r=await api.patch("/api/admin/settings",{[key]:!settings[key]});
   setSettings(r.data); setMessage("Settings saved");
  } catch(err) {
   setMessage(err.response?.data?.detail||"Only administrators can change AI settings");
  }
 }
 if(loadError)return (
  <>
   <div className="page-title"><div><p>SYSTEM CONFIGURATION</p><h1>AI settings</h1></div></div>
   <div className="staff-load-error">{loadError}</div>
  </>
 );
 if(!settings)return <div className="staff-empty">Loading AI settings...</div>;
 const controls=[
  ["policy_answering_enabled","Policy question answering","Allow the AI to answer policy and process questions."],
  ["resolution_suggestions_enabled","Resolution suggestions","Allow the AI to recommend customer resolution steps."],
  ["automatic_ticket_creation_enabled","Automatic ticket creation","Create tickets when the AI determines one is needed."],
  ["escalation_recommendations_enabled","Escalation recommendations","Allow the AI to recommend human escalation."],
  ["high_priority_ai_handling_enabled","High-priority AI handling","Permit AI handling for high-priority complaints."]
 ];
 return (
  <>
   <div className="page-title"><div><p>SYSTEM CONFIGURATION</p><h1>AI settings</h1></div></div>
   {message&&<div className="action-message">{message}</div>}
   <Panel title="AI policy controls">
    <div className="settings-list">
     {controls.map(([key,title,description])=>(
      <div className="setting-row" key={key}>
       <div><strong>{title}</strong><p>{description}</p></div>
       <button className={`toggle ${settings[key]?"on":""}`} onClick={()=>update(key)} aria-label={`Toggle ${title}`}><i></i></button>
      </div>
     ))}
    </div>
    <div className="settings-meta">Last updated: {settings.updated_at||"Never"}</div>
   </Panel>
  </>
 );
}

export default function App(){
 return <Routes><Route path="/login" element={<Login/>}/><Route path="/*" element={<Protected><Shell/></Protected>}/></Routes>;
}
