import { useEffect, useMemo, useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate, useParams } from "react-router-dom";
import { Search, ShoppingBag, User, Heart, ChevronRight, Minus, Plus, Trash2, MessageCircle, Send, X, Package, Ticket, LogOut } from "lucide-react";
import { api } from "./api";
import { useAuth } from "./context/AuthContext";

const INR = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});
const PENDING_PROFILE_SYNC_KEY = "shopsphere-pending-profile-sync";

function formatINR(value) {
  return INR.format(Number(value) || 0);
}

function optimizedImageUrl(value, width = 800) {
  if (!value) return "";
  try {
    const url = new URL(value);
    if (url.hostname === "images.unsplash.com") {
      url.searchParams.set("auto", "format");
      url.searchParams.set("fit", "crop");
      url.searchParams.set("w", String(width));
      url.searchParams.set("q", "75");
    }
    return url.toString();
  } catch {
    return value;
  }
}

function ProductPhoto({ product, detail = false }) {
  const [failed, setFailed] = useState(false);
  if (!product.image_url || failed) return <Package size={detail ? 120 : 64} />;
  return (
    <img
      src={optimizedImageUrl(product.image_url, detail ? 1200 : 640)}
      alt={product.name}
      loading={detail ? "eager" : "lazy"}
      fetchPriority={detail ? "high" : "auto"}
      decoding="async"
      onError={() => setFailed(true)}
    />
  );
}

function Protected({ children }) {
  const { user, loading, role, roleError, firebaseConfigured } = useAuth();
  if (loading) return <div className="page-state">Verifying customer access...</div>;
  if (!firebaseConfigured) return <Navigate to="/login" replace />;
  if (!user) return <Navigate to="/login" replace />;
  if (role !== "customer") {
    return <Navigate to="/login" replace state={{ roleError: roleError || "A customer account is required." }} />;
  }
  return children;
}

function Header({ cartCount, favoriteCount }) {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useAuth();
  const [search, setSearch] = useState(() => new URLSearchParams(location.search).get("search") || "");
  useEffect(() => {
    setSearch(new URLSearchParams(location.search).get("search") || "");
  }, [location.search]);
  function submit(e) {
    e.preventDefault();
    const params = new URLSearchParams(location.search);
    if (search.trim()) params.set("search", search.trim());
    else params.delete("search");
    navigate(`/?${params.toString()}`);
  }
  return (
    <header>
      <nav className="nav shell">
        <button className="brand" onClick={() => navigate("/")}>SHOP<span>SPHERE</span></button>
        <form className="search" onSubmit={submit}>
          <Search size={18} />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search products" />
        </form>
        <div className="nav-actions">
          {user ? <button title="Profile" aria-label="Account" onClick={() => navigate("/profile")}><User size={20} /><span>Account</span></button> : <button aria-label="Sign in" onClick={() => navigate("/login")}><User size={20} /><span>Sign in</span></button>}
          <button title="Saved items" aria-label="Saved items" onClick={() => navigate("/favorites")}><Heart size={20} /><span>Saved</span>{favoriteCount > 0 && <b>{favoriteCount}</b>}</button>
          <button title="Cart" aria-label="Cart" onClick={() => navigate("/cart")}><ShoppingBag size={20} /><span>Cart</span>{cartCount > 0 && <b>{cartCount}</b>}</button>
          {user && <button title="Sign out" onClick={async () => { await logout(); navigate("/"); }}><LogOut size={18} /></button>}
        </div>
      </nav>
    </header>
  );
}

function Footer() {
  const navigate=useNavigate();
  return <footer><div className="shell footer-grid"><div><div className="brand footer-brand">SHOP<span>SPHERE</span></div><p>Everyday essentials, considered with care.</p><a className="portal-home-link" href="/">Choose a portal</a></div><div><strong>Shop</strong><button onClick={()=>navigate("/?sort=newest")}>New arrivals</button><button onClick={()=>navigate("/?sort=featured")}>Featured picks</button><button onClick={()=>navigate("/#categories")}>Browse categories</button></div><div><strong>Support</strong><button onClick={()=>navigate("/profile")}>My tickets</button><button onClick={()=>navigate("/conversations")}>Conversations</button><button onClick={()=>navigate("/cart")}>My cart</button></div></div></footer>;
}

function Home({ addToCart, favorites, toggleFavorite }) {
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const location = useLocation();
  const navigate = useNavigate();
  const query = new URLSearchParams(location.search);
  const search = query.get("search") || "";
  const category = query.get("category") || "";
  const sort = query.get("sort") || "all";
  const collectionTitle = sort === "newest" ? "New arrivals" : sort === "featured" ? "Featured picks" : "Shop all products";
  const heroProduct = products.find((product) => product.featured) || products[0];

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    Promise.all([
      api.get("/api/products", { params: { search, category, sort } }),
      api.get("/api/products/categories"),
    ])
      .then(([productRes, categoryRes]) => {
        if (!active) return;
        setProducts(productRes.data.items || []);
        setCategories(categoryRes.data.items || []);
      })
      .catch(() => {
        if (active) setError("The product catalogue is unavailable. Please try again later.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [search, category, sort]);

  useEffect(() => {
    if (location.hash === "#categories") {
      requestAnimationFrame(() => document.getElementById("categories")?.scrollIntoView({ behavior: "smooth" }));
    }
  }, [location.hash]);

  function chooseCategory(value) {
    const params = new URLSearchParams(location.search);
    if (value) params.set("category", value);
    else params.delete("category");
    navigate(`/?${params.toString()}`);
  }

  return (
    <>
      <section className="hero shell">
        <div className="hero-copy">
          <p className="eyebrow">SHOPSPHERE INDIA · EVERYDAY FINDS</p>
          <h1>Thoughtful finds for everyday living.</h1>
          <p>Explore useful technology, easy-wear styles, and little upgrades for your home.</p>
          <button className="primary" onClick={() => document.getElementById("catalogue")?.scrollIntoView({ behavior: "smooth" })}>Explore the collection <ChevronRight size={17} /></button>
        </div>
        <div className="hero-art">
          {heroProduct ? (
            <article className="hero-product">
              <button
                type="button"
                className="hero-product-image"
                aria-label={`View ${heroProduct.name}`}
                onClick={() => navigate(`/product/${heroProduct.id}`)}
              >
                <ProductPhoto product={heroProduct} />
              </button>
              <div className="hero-product-info">
                <span>{heroProduct.featured ? "FEATURED PICK" : "IN THE COLLECTION"}</span>
                <strong>{heroProduct.name}</strong>
                <b>{formatINR(heroProduct.price)}</b>
              </div>
            </article>
          ) : <div className="hero-circle"><Package size={100} strokeWidth={1} /></div>}
        </div>
      </section>

      <section id="categories" className="category-section" aria-label="Product categories">
        <div className="shell">
          <div className="category-heading">
            <p className="eyebrow">FIND YOUR NEXT FAVOURITE</p>
            <h2>Browse by category</h2>
          </div>
          <div className="category-strip">
            <button className={!category ? "active" : ""} aria-pressed={!category} onClick={() => chooseCategory("")}>All products</button>
            {categories.map((item) => <button className={category === item ? "active" : ""} aria-pressed={category === item} key={item} onClick={() => chooseCategory(item)}>{item}</button>)}
            {!categories.length && <span className="muted">No product categories are available.</span>}
          </div>
        </div>
      </section>

      <section className="shopping-highlights shell" aria-label="ShopSphere highlights">
        <article><span>01</span><div><strong>Everyday essentials</strong><p>Useful finds across tech, style, and home.</p></div></article>
        <article><span>02</span><div><strong>Clear INR pricing</strong><p>Prices shown in Indian rupees across the store.</p></div></article>
        <article><span>03</span><div><strong>Support close at hand</strong><p>Get help from your account or the support chat.</p></div></article>
      </section>

      <section id="catalogue" className="catalogue shell">
        <div className="section-heading">
          <div><p className="eyebrow">SHOPSPHERE COLLECTION</p><h2>{collectionTitle}</h2></div>
          <div className="catalogue-actions">
            {!loading && !error && <span>{products.length} {products.length === 1 ? "item" : "items"}</span>}
            <button type="button" className="text-button" onClick={() => navigate("/?sort=newest")}>New arrivals <ChevronRight size={16} /></button>
          </div>
        </div>
        {loading && <div className="page-state">Loading products...</div>}
        {error && <div className="error-state">{error}</div>}
        {!loading && !error && !products.length && <div className="empty-state"><Package size={38} /><h3>No products found</h3><p>Try a different search or category.</p></div>}
        <div className="product-grid">
          {products.map((product) => <ProductCard key={product.id} product={product} addToCart={addToCart} isFavorite={favorites.includes(product.id)} toggleFavorite={toggleFavorite} />)}
        </div>
      </section>
    </>
  );
}

function ProductCard({ product, addToCart, isFavorite, toggleFavorite }) {
  const navigate = useNavigate();
  return (
    <article className="product-card">
      <div className="product-image-wrap">
        <button className="product-image" aria-label={`View ${product.name}`} onClick={() => navigate(`/product/${product.id}`)}>
          <ProductPhoto product={product} />
        </button>
        {product.featured && <span className="product-badge">Featured</span>}
        {!product.featured && product.stock > 0 && product.stock <= 5 && <span className="product-badge low-stock-badge">Low stock</span>}
        <button className={`wish ${isFavorite ? "active" : ""}`} aria-label={isFavorite ? `Remove ${product.name} from saved items` : `Save ${product.name}`} aria-pressed={isFavorite} onClick={() => toggleFavorite(product.id)}>
          <Heart size={17} fill={isFavorite ? "currentColor" : "none"} />
        </button>
      </div>
      <div className="product-info">
        <p>{product.category}</p>
        <button className="product-name" onClick={() => navigate(`/product/${product.id}`)}>{product.name}</button>
        <div><strong>{formatINR(product.price)}</strong><button className="quick-add" onClick={() => addToCart(product)}><Plus size={16} /> Add</button></div>
      </div>
    </article>
  );
}

function ProductDetail({ addToCart, favoriteIds, toggleFavorite }) {
  const { id } = useParams();
  const isFavorite = favoriteIds.includes(id);
  const [product, setProduct] = useState(null);
  const [qty, setQty] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api.get(`/api/products/${id}`)
      .then(r => { if (active) setProduct(r.data); })
      .catch(() => { if (active) setError("This product could not be loaded."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id]);
  if (loading) return <div className="page-state">Loading product...</div>;
  if (error || !product) return <div className="error-state">{error || "This product is unavailable."}</div>;
  return <div className="shell product-detail"><div className="detail-image"><ProductPhoto product={product} detail /></div><div className="detail-copy"><p className="eyebrow">{product.category}</p><h1>{product.name}</h1><strong className="detail-price">{formatINR(product.price)}</strong><p>{product.description}</p><p className="stock">{product.stock > 0 ? `In stock · ${product.stock} available` : "Currently unavailable"}</p><div className="buy-row"><div className="qty"><button aria-label="Decrease quantity" onClick={() => setQty(Math.max(1, qty - 1))}><Minus size={16} /></button><span>{qty}</span><button aria-label="Increase quantity" onClick={() => setQty(qty + 1)}><Plus size={16} /></button></div><button className="primary" disabled={!product.stock} onClick={() => addToCart(product, qty)}>Add to cart</button><button className={`save-product ${isFavorite ? "active" : ""}`} aria-label={isFavorite ? "Remove from saved items" : "Save item"} aria-pressed={isFavorite} onClick={() => toggleFavorite(product.id)}><Heart fill={isFavorite ? "currentColor" : "none"} size={18}/></button></div></div></div>;
}

function Favorites({ favoriteIds, toggleFavorite, addToCart }) {
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.get("/api/products")
      .then(r => { if (active) setProducts(r.data.items || []); })
      .catch(() => { if (active) setError("Saved items could not be loaded."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  const saved = products.filter(product => favoriteIds.includes(product.id));
  return <div className="shell saved-page"><div className="section-heading"><div><p className="eyebrow">YOUR LIST</p><h1>Saved items</h1></div></div>{loading && <div className="page-state">Loading saved items...</div>}{error && <div className="error-state">{error}</div>}{!loading && !error && !saved.length && <div className="empty-state"><Heart size={38}/><h3>No saved items yet</h3><p>Save products with the heart button and they will appear here.</p></div>}<div className="product-grid">{saved.map(product => <ProductCard key={product.id} product={product} addToCart={addToCart} isFavorite toggleFavorite={toggleFavorite}/>)}</div></div>;
}

function Cart({ cart, setCart }) {
  const navigate = useNavigate();
  const subtotal = cart.reduce((sum, item) => sum + item.price * item.quantity, 0);
  function update(id, delta) { setCart(cart.map(i => i.id === id ? { ...i, quantity: Math.max(1, i.quantity + delta) } : i)); }
  return <div className="shell cart-page"><div className="section-heading"><h1>Shopping cart</h1></div>{!cart.length ? <div className="empty-state"><ShoppingBag size={38} /><h3>Your cart is empty</h3><button className="primary" onClick={() => navigate("/")}>Continue shopping</button></div> : <div className="cart-layout"><div className="cart-list">{cart.map(item => <div className="cart-row" key={item.id}><div className="cart-thumb"><ProductPhoto product={item}/></div><div className="cart-name"><strong>{item.name}</strong><span>{formatINR(item.price)}</span></div><div className="qty"><button aria-label={`Decrease ${item.name} quantity`} onClick={() => update(item.id, -1)}><Minus size={15} /></button><span>{item.quantity}</span><button aria-label={`Increase ${item.name} quantity`} onClick={() => update(item.id, 1)}><Plus size={15} /></button></div><strong>{formatINR(item.price * item.quantity)}</strong><button className="icon-button" aria-label={`Remove ${item.name}`} onClick={() => setCart(cart.filter(i => i.id !== item.id))}><Trash2 size={17} /></button></div>)}</div><aside className="summary"><h3>Order summary</h3><div><span>Subtotal</span><strong>{formatINR(subtotal)}</strong></div><div><span>Delivery and taxes</span><strong>Confirmed before order</strong></div><hr/><div className="total"><span>Subtotal</span><strong>{formatINR(subtotal)}</strong></div><p className="summary-note">Delivery charges and taxes are not included in this subtotal.</p><button className="primary" onClick={() => alert("Checkout is not enabled in this MVP.")}>Proceed to checkout</button></aside></div>}</div>;
}

function AuthPage({ mode }) {
  const { login, register, user: currentUser } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [pendingProfile, setPendingProfile] = useState(() => (
    mode === "register" && sessionStorage.getItem(PENDING_PROFILE_SYNC_KEY) === "true"
      ? { user: null, name: "" }
      : null
  ));
  const [saving, setSaving] = useState(false);
  const initialRoleError = location.state?.roleError || "";
  const [error, setError] = useState(
    /customer/i.test(initialRoleError)
      ? "This account does not have customer access. Use a customer account or ask an administrator to update its role."
      : initialRoleError,
  );

  useEffect(() => {
    if (pendingProfile && !pendingProfile.user && currentUser) {
      setPendingProfile({
        user: currentUser,
        name: currentUser.displayName || "",
      });
    }
  }, [pendingProfile, currentUser]);

  async function syncProfile(firebaseUser, profileName) {
    await api.post("/api/customers/me/sync", {
      name: profileName || firebaseUser.displayName || email.split("@")[0],
      phone: null,
    });
  }

  async function retryProfileSetup() {
    if (!pendingProfile) return;
    setSaving(true);
    setError("");
    try {
      await syncProfile(pendingProfile.user, pendingProfile.name);
      sessionStorage.removeItem(PENDING_PROFILE_SYNC_KEY);
      setPendingProfile(null);
      window.location.assign("/shop/profile");
    } catch (syncError) {
      setError(
        syncError.response?.data?.detail ||
          "Your account exists, but profile setup still cannot reach the backend. Start the backend and retry.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function submit(e) {
    e.preventDefault();
    setError("");
    if (mode === "register" && password !== confirm) return setError("Passwords do not match.");
    if (password.length < 6) return setError("Password must be at least 6 characters.");
    setSaving(true);
    let firebaseUser = null;
    try {
      if (mode === "register") {
        const result = await register(name, email, password);
        firebaseUser = result.user;
        sessionStorage.setItem(PENDING_PROFILE_SYNC_KEY, "true");
        setPendingProfile({ user: result.user, name });
        await syncProfile(result.user, name);
        sessionStorage.removeItem(PENDING_PROFILE_SYNC_KEY);
        setPendingProfile(null);
      } else {
        const result = await login(email, password);
        firebaseUser = result.user;
        const response = await api.get("/api/customers/me");
        if (!response.data.created_at) {
          await syncProfile(result.user, result.user.displayName || email.split("@")[0]);
        }
        sessionStorage.removeItem(PENDING_PROFILE_SYNC_KEY);
      }
      if (mode === "register") window.location.assign("/shop/profile");
      else navigate("/profile");
    } catch (authError) {
      if (mode === "register" && firebaseUser) {
        setError(
          authError.response?.data?.detail ||
            "Your account was created, but profile setup could not reach the backend. Start the backend, then retry profile setup. Do not create the account again.",
        );
      } else if (firebaseUser && !authError.response) {
        setError("You are signed in, but customer profile verification could not reach the backend. Start the backend and try again.");
      } else if (authError.response?.status === 403) {
        setError("This account does not have customer access. Use a customer account or ask an administrator to update its role.");
      } else {
        setError(authError.message?.replace("Firebase:", "") || "Authentication failed.");
      }
    } finally {
      setSaving(false);
    }
  }
  return (
    <div className="auth-page">
      <form className="auth-card" onSubmit={submit}>
        <div className="brand">SHOP<span>SPHERE</span></div>
        <h1>{mode === "register" ? "Create your account" : "Welcome back"}</h1>
        {mode === "register" && <label>Full name<input required value={name} onChange={e => setName(e.target.value)} /></label>}
        <label>Email<input type="email" required value={email} onChange={e => setEmail(e.target.value)} /></label>
        <label>Password<input type="password" required value={password} onChange={e => setPassword(e.target.value)} /></label>
        {mode === "register" && <label>Confirm password<input type="password" required value={confirm} onChange={e => setConfirm(e.target.value)} /></label>}
        {error && <div className="form-error" role="alert">{error}</div>}
        {pendingProfile ? (
          <button className="primary" type="button" onClick={retryProfileSetup} disabled={saving || !pendingProfile.user}>
            {saving ? "Retrying profile setup..." : pendingProfile.user ? "Retry profile setup" : "Restoring account session..."}
          </button>
        ) : (
          <button className="primary" type="submit" disabled={saving}>
            {saving ? "Please wait..." : mode === "register" ? "Create account" : "Sign in"}
          </button>
        )}
        <button type="button" className="text-button" onClick={() => navigate(mode === "register" ? "/login" : "/register")} disabled={saving}>
          {mode === "register" ? "Already have an account? Sign in" : "New here? Create an account"}
        </button>
      </form>
    </div>
  );
}

function Profile() {
  const { user } = useAuth();
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.get("/api/tickets/my")
      .then(r => { if (active) setTickets(r.data.items || []); })
      .catch(() => { if (active) setError("Your tickets could not be loaded. Please try again."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  const open = tickets.filter(t => t.status === "Open").length;
  const pending = tickets.filter(t => ["Pending", "In Progress", "Escalated"].includes(t.status)).length;
  const resolved = tickets.filter(t => ["Resolved", "Closed"].includes(t.status)).length;
  const navigate = useNavigate();
  return <div className="shell profile-page"><aside className="profile-nav"><button className="active"><User size={18}/> Profile</button><button onClick={() => navigate("/conversations")}><MessageCircle size={18}/> Conversations</button><button onClick={() => document.getElementById("tickets")?.scrollIntoView()}><Ticket size={18}/> My tickets</button></aside><main><h1>My account</h1><div className="profile-card"><div className="avatar">{(user?.displayName || user?.email || "C").slice(0, 1).toUpperCase()}</div><div><h3>{user?.displayName || "ShopSphere customer"}</h3><p>{user?.email}</p></div></div><div id="tickets"><div className="section-heading"><h2>My tickets</h2></div>{loading ? <div className="page-state">Loading your tickets...</div> : error ? <div className="error-state">{error}</div> : <><div className="stat-grid"><Stat label="Total" value={tickets.length}/><Stat label="Open" value={open}/><Stat label="Pending" value={pending}/><Stat label="Resolved" value={resolved}/></div><TicketList tickets={tickets}/></>}</div></main></div>;
}

function Stat({ label, value }) { return <div className="mini-stat"><span>{label}</span><strong>{value}</strong></div>; }

function TicketList({ tickets }) {
  const navigate = useNavigate();
  if (!tickets.length) return <div className="empty-state compact"><Ticket size={32}/><h3>No support tickets</h3><p>Tickets created by your support conversations appear here.</p></div>;
  return <div className="ticket-list">{tickets.map(ticket => <button className="ticket-row" key={ticket.ticket_id} onClick={() => navigate(`/tickets/${ticket.ticket_id}`)}><div><strong>{ticket.subject}</strong><span>#{ticket.ticket_id?.slice(0, 8)}</span></div><div><span className={`status ${ticket.status?.toLowerCase().replace(" ", "-")}`}>{ticket.status}</span><span>{ticket.category}</span></div><ChevronRight size={18}/></button>)}</div>;
}

function TicketDetail() {
  const { id } = useParams();
  const [ticket, setTicket] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api.get(`/api/tickets/${id}`)
      .then(r => { if (active) setTicket(r.data); })
      .catch(() => { if (active) setError("This ticket could not be loaded."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id]);
  if (loading) return <div className="page-state">Loading ticket...</div>;
  if (error || !ticket) return <div className="error-state">{error || "This ticket is unavailable."}</div>;
  return <div className="shell ticket-detail"><button className="text-button" onClick={() => window.history.back()}>← Back</button><div className="ticket-detail-card"><p className="eyebrow">TICKET #{ticket.ticket_id?.slice(0, 8)}</p><h1>{ticket.subject}</h1><div className="ticket-meta"><span><b>Status</b> {ticket.status}</span><span><b>Priority</b> {ticket.priority}</span><span><b>Category</b> {ticket.category}</span></div><h3>Complaint</h3><p>{ticket.description}</p>{ticket.ai_summary && <><h3>AI summary</h3><p>{ticket.ai_summary}</p></>}</div></div>;
}

function AgentMessageDetails({ message }) {
  const activity = message.agent_activity || [];
  const evidence = message.source_details || [];
  return (
    <>
      {message.issue_summary && (
        <p className="agent-case-summary"><strong>What I understood:</strong> {message.issue_summary}</p>
      )}
      {activity.length > 0 && (
        <details className="agent-activity">
          <summary>What I checked</summary>
          <ol>
            {activity.map((step, index) => (
              <li className={`agent-step ${step.status}`} key={`${step.step}-${index}`}>
                <strong>{step.title}</strong>
                <span>{step.detail}</span>
              </li>
            ))}
          </ol>
        </details>
      )}
      {evidence.length > 0 && (
        <details className="agent-evidence">
          <summary>Policy evidence ({evidence.length})</summary>
          <ul>
            {evidence.map((source, index) => (
              <li key={`${source.document_name}-${source.chunk_number}-${index}`}>
                <strong>{source.document_name}</strong>
                <span>{source.version || "unversioned"} · {source.approval_status || "unverified"}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}

function ConversationHistory() {
  const [conversations,setConversations]=useState([]);
  const [selected,setSelected]=useState(null);
  const [detail,setDetail]=useState(null);
  const [error,setError]=useState("");
  const [listError,setListError]=useState("");
  const navigate=useNavigate();
  useEffect(()=>{
    api.get("/api/chat/conversations")
      .then(r=>setConversations(r.data.items||[]))
      .catch(()=>setListError("Conversation history could not be loaded. Please try again."));
  },[]);
  async function openConversation(conversation){
    setSelected(conversation.conversation_id);
    setError("");
    try {
      const r=await api.get(`/api/chat/conversations/${conversation.conversation_id}`);
      setDetail(r.data);
    } catch {
      setDetail(null);
      setError("This conversation could not be loaded.");
    }
  }
  return (
    <div className="shell conversation-page">
      <div className="section-heading"><div><p className="eyebrow">SUPPORT HISTORY</p><h1>Conversations</h1></div></div>
      <div className="conversation-layout">
        <aside className="conversation-list">
          {listError?<div className="error-state">{listError}</div>:conversations.length?conversations.map(conversation=>(
            <button key={conversation.conversation_id} className={selected===conversation.conversation_id?"active":""} onClick={()=>openConversation(conversation)}>
              <strong>Conversation #{conversation.conversation_id.slice(0,8)}</strong>
              <span>{conversation.updated_at?.slice(0,10)||"Recently"}</span>
            </button>
          )):<div className="empty-state compact"><MessageCircle size={32}/><h3>No conversations yet</h3></div>}
        </aside>
        <section className="conversation-detail">
          {error?<div className="error-state">{error}</div>:!detail?<div className="empty-state"><MessageCircle size={32}/><p>Select a conversation to view its messages.</p></div>:
            <>
              {detail.tickets?.length>0&&<div className="related-tickets"><strong>Related tickets</strong>{detail.tickets.map(ticket=><button key={ticket.ticket_id} onClick={()=>navigate(`/tickets/${ticket.ticket_id}`)}>#{ticket.ticket_id.slice(0,8)} · {ticket.status}</button>)}</div>}
              <div className="history-messages">
                {detail.messages.map(message=>(
                  <div key={message.message_id} className={`history-message ${message.sender}`}>
                    <div>
                      <strong>{message.sender==="customer"?"You":"ShopSphere Support"}</strong>
                      <p>{message.message}</p>
                      {message.sender==="assistant"&&<AgentMessageDetails message={message}/>}
                      {message.sender==="assistant"&&!message.source_details?.length&&message.sources?.length>0&&<small>Sources: {message.sources.join(", ")}</small>}
                      <time>{message.timestamp?.replace("T"," ").slice(0,16)||""}</time>
                    </div>
                  </div>
                ))}
              </div>
            </>
          }
        </section>
      </div>
    </div>
  );
}

function SupportChat() {
  const { user, role } = useAuth();
  const canChat = Boolean(user && role === "customer");
  const greetingName = user?.displayName?.trim() || "there";
  const [open, setOpen] = useState(false);
  const [conversationId, setConversationId] = useState("");
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState("");
  const [consentTicket,setConsentTicket]=useState(null);
  const [savingFeedbackId,setSavingFeedbackId]=useState("");
  const conversationStorageKey = user?.uid
    ? `shopsphere-chat-conversation:${user.uid}`
    : null;

  useEffect(() => {
    if (!user?.uid || role !== "customer") {
      setConversationId("");
      setMessages([]);
      return;
    }

    const storageKey = `shopsphere-chat-conversation:${user.uid}`;
    const savedConversationId = sessionStorage.getItem(storageKey);
    if (!savedConversationId) {
      setConversationId("");
      setMessages([]);
      return;
    }

    let active = true;
    setConversationId(savedConversationId);
    api.get(`/api/chat/conversations/${savedConversationId}`)
      .then(response => {
        if (!active) return;
        if (!response.data.conversation) {
          sessionStorage.removeItem(storageKey);
          setConversationId("");
          setMessages([]);
          return;
        }
        setNotice("");
        setMessages((response.data.messages || []).map(message => ({
          message_id: message.message_id,
          sender: message.sender,
          message: message.message,
          timestamp: message.timestamp,
          sources: message.sources || [],
          source_details: message.source_details || [],
          issue_summary: message.issue_summary || "",
          requested_outcome: message.requested_outcome || "",
          clarification_needed: Boolean(message.clarification_needed),
          agent_activity: message.agent_activity || [],
          feedback: message.feedback || "",
        })));
      })
      .catch(() => {
        if (active) setNotice("Your previous conversation could not be loaded. You can still send a new message.");
      });
    return () => {
      active = false;
    };
  }, [user?.uid, role]);

  useEffect(() => {
    if (conversationStorageKey && conversationId) {
      sessionStorage.setItem(conversationStorageKey, conversationId);
    }
  }, [conversationStorageKey, conversationId]);

  async function send(e) {
    e.preventDefault();
    if (!canChat || !text.trim() || sending) return;
    setSending(true);
    const outgoing = text.trim();
    setText("");
    setMessages(m => [...m, { sender: "customer", message: outgoing, timestamp: new Date().toISOString() }]);
    try {
      const response = await api.post("/api/chat/message", { conversation_id: conversationId || null, message: outgoing });
      if (user?.uid) {
        sessionStorage.setItem(
          `shopsphere-chat-conversation:${user.uid}`,
          response.data.conversation_id,
        );
      }
      setConversationId(response.data.conversation_id);
      setMessages(m => [...m, {
        message_id: response.data.assistant_message_id,
        sender: "assistant",
        message: response.data.reply,
        timestamp: new Date().toISOString(),
        sources: response.data.sources,
        source_details: response.data.source_details || [],
        issue_summary: response.data.issue_summary || "",
        requested_outcome: response.data.requested_outcome || "",
        clarification_needed: Boolean(response.data.clarification_needed),
        agent_activity: response.data.agent_activity || [],
        feedback: "",
      }]);
      if (response.data.ticket) setNotice(response.data.ticket.duplicate?"An existing support ticket for this conversation was retained.":`Support ticket ${response.data.ticket.ticket_id.slice(0, 8)} was created.`);
      else if (response.data.consent_required) {
        setConsentTicket({
          conversation_id: response.data.conversation_id,
          subject: outgoing.slice(0,200),
          description: outgoing,
          category: response.data.category||"general",
          priority: String(response.data.priority||"Medium").replace(/^./, c=>c.toUpperCase()),
        });
        setNotice("The AI recommends a support ticket. Please confirm below.");
      }
      else if (response.data.needs_escalation) setNotice("Your request was marked for human escalation.");
    } catch {
      setMessages(m => [...m, { sender: "assistant", message: "We could not reach support at this time. Please try again.", timestamp: new Date().toISOString() }]);
    } finally {
      setSending(false);
    }
  }

  async function submitFeedback(message, rating) {
    if (!canChat || !conversationId || !message.message_id || savingFeedbackId) return;
    setSavingFeedbackId(message.message_id);
    try {
      await api.post(
        `/api/chat/conversations/${conversationId}/messages/${message.message_id}/feedback`,
        { rating },
      );
      setMessages(current => current.map(item => item.message_id === message.message_id
        ? { ...item, feedback: rating }
        : item));
    } catch {
      setNotice("Your feedback could not be saved. Please try again.");
    } finally {
      setSavingFeedbackId("");
    }
  }

  async function confirmTicket() {
    if (!consentTicket) return;
    try {
      const response = await api.post("/api/tickets", consentTicket);
      setNotice(
        response.data.duplicate
          ? "An existing ticket for this conversation was retained."
          : `Support ticket ${response.data.ticket_id.slice(0, 8)} was created.`,
      );
      setConsentTicket(null);
    } catch {
      setNotice("We could not create the ticket. Please try again.");
    }
  }
  return (
    <>
      <button
        className="chat-launch"
        onClick={() => setOpen(value => !value)}
        aria-label={open ? "Close support chat" : "Open support chat"}
      >
        {open ? <X /> : <MessageCircle />}
      </button>
      {open && (
        <aside className="chat-window" aria-label="ShopSphere support chat">
          <header>
            <div>
              <strong>ShopSphere Support</strong>
              <span><i /> Customer care</span>
            </div>
            <button onClick={() => setOpen(false)} aria-label="Close chat"><X size={17} /></button>
          </header>
          {notice && <div className="chat-notice" role="status">{notice}</div>}
          {user && role !== "customer" && (
            <div className="chat-notice">Sign in with a customer account to contact support.</div>
          )}
          {consentTicket && (
            <div className="ticket-consent">
              <span>Create a support ticket for this complaint?</span>
              <div>
                <button onClick={confirmTicket}>Create ticket</button>
                <button onClick={() => {
                  setConsentTicket(null);
                  setNotice("Ticket creation cancelled.");
                }}>Not now</button>
              </div>
            </div>
          )}
          <div className="chat-messages" role="log" aria-live="polite">
            {!messages.length && (
              <div className="message assistant">
                <div><strong>Hello, {greetingName}!</strong><br />How can I help you today?</div>
              </div>
            )}
            {messages.map((message, index) => (
              <div key={`${message.timestamp}-${index}`} className={`message ${message.sender}`}>
                <div>{message.message}</div>
                {message.sender === "assistant" && <AgentMessageDetails message={message} />}
                {message.sender === "assistant" && !message.source_details?.length && message.sources?.length > 0 && (
                  <small>Sources: {message.sources.join(", ")}</small>
                )}
                <time>
                  {message.timestamp
                    ? new Date(message.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
                    : ""}
                </time>
                {message.sender === "assistant" && message.message_id && canChat && (
                  message.feedback
                    ? <small>Thanks for your feedback.</small>
                    : <div className="chat-feedback">
                      <span>Helpful?</span>
                      <button
                        type="button"
                        disabled={savingFeedbackId === message.message_id}
                        onClick={() => submitFeedback(message, "helpful")}
                      >Yes</button>
                      <button
                        type="button"
                        disabled={savingFeedbackId === message.message_id}
                        onClick={() => submitFeedback(message, "not_helpful")}
                      >No</button>
                    </div>
                )}
              </div>
            ))}
          </div>
          {sending && <div className="typing" role="status">Reviewing your request...</div>}
          <form className="chat-form" onSubmit={send}>
            <input
              value={text}
              onChange={event => setText(event.target.value)}
              placeholder={canChat ? "Write a message..." : user ? "Customer account required" : "Sign in to send a message"}
              disabled={!canChat || sending}
              aria-label="Message to support"
            />
            <button type="submit" disabled={!canChat || !text.trim() || sending} aria-label="Send message">
              <Send size={17} />
            </button>
          </form>
        </aside>
      )}
    </>
  );
}

function readStoredArray(key) {
  const raw = localStorage.getItem(key);
  if (!raw) return [];
  try {
    const value = JSON.parse(raw);
    if (Array.isArray(value)) return value;
    console.warn(`Ignoring invalid ${key} data; expected an array.`);
  } catch (error) {
    console.warn(`Ignoring invalid ${key} data.`, error);
  }
  return [];
}

function loadCart() {
  const legacyUsdToInr = 92.35;
  return readStoredArray("shopsphere-cart").flatMap((item) => {
    const price = Number(item.price);
    if (!Number.isFinite(price)) return [];
    if (item.currency === "INR") return [{ ...item, price: Math.round(price), currency: "INR" }];
    if (!item.currency || item.currency === "USD") {
      return [{ ...item, price: Math.round(price * legacyUsdToInr), currency: "INR" }];
    }
    console.warn(`Ignoring cart item with unsupported currency ${item.currency}.`);
    return [];
  });
}

export default function App() {
  const [cart, setCart] = useState(loadCart);
  const [favorites, setFavorites] = useState(() => readStoredArray("shopsphere-favorites"));
  const location = useLocation();
  const isAuthRoute = location.pathname === "/login" || location.pathname === "/register";
  useEffect(() => localStorage.setItem("shopsphere-cart", JSON.stringify(cart)), [cart]);
  useEffect(() => localStorage.setItem("shopsphere-favorites", JSON.stringify(favorites)), [favorites]);
  function addToCart(product, quantity = 1) {
    setCart(items => {
      const existing = items.find(item => item.id === product.id);
      return existing ? items.map(item => item.id === product.id ? { ...item, quantity: item.quantity + quantity } : item) : [...items, { ...product, currency: "INR", quantity }];
    });
  }
  function toggleFavorite(productId) {
    setFavorites(items => items.includes(productId) ? items.filter(id => id !== productId) : [...items, productId]);
  }
  const cartCount = useMemo(() => cart.reduce((sum, item) => sum + item.quantity, 0), [cart]);
  return <>
    {!isAuthRoute && <Header cartCount={cartCount} favoriteCount={favorites.length}/>}
    <Routes>
      <Route path="/" element={<Home addToCart={addToCart} favorites={favorites} toggleFavorite={toggleFavorite}/>}/>
      <Route path="/product/:id" element={<ProductDetail addToCart={addToCart} favoriteIds={favorites} toggleFavorite={toggleFavorite}/>}/>
      <Route path="/favorites" element={<Favorites favoriteIds={favorites} toggleFavorite={toggleFavorite} addToCart={addToCart}/>}/>
      <Route path="/cart" element={<Cart cart={cart} setCart={setCart}/>}/>
      <Route path="/login" element={<AuthPage mode="login"/>}/>
      <Route path="/register" element={<AuthPage mode="register"/>}/>
      <Route path="/profile" element={<Protected><Profile/></Protected>}/>
      <Route path="/conversations" element={<Protected><ConversationHistory/></Protected>}/>
      <Route path="/tickets/:id" element={<Protected><TicketDetail/></Protected>}/>
      <Route path="*" element={<Navigate to="/" replace/>}/>
    </Routes>
    {!isAuthRoute && <Footer/>}
    {!isAuthRoute && <SupportChat/>}
  </>;
}
