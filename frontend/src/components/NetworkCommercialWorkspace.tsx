import { useEffect, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";
type Session = { access_token:string };
type Assessment = { id:string; transaction_reference:string|null; transaction_type:string; buyer_business_name:string; supplier_business_name:string; currency:string; gross_amount:string; commission_percent:string|null; commission_amount:string|null; supplier_net_amount:string|null; status:string };
type Dispute = { id:string; reference:string|null; transaction_type:string; buyer_business_name:string; supplier_business_name:string; reason:string; description:string; status:string; resolution:string|null; messages:{id:string;business_name:string;message:string;created_at:string}[] };
type Rule = { id:string; listing_type:string; category:string|null; rate_percent:string; currency:string; active:boolean };
export default function NetworkCommercialWorkspace({session}:{session:Session}) {
 const [assessments,setAssessments]=useState<Assessment[]>([]);
 const [disputes,setDisputes]=useState<Dispute[]>([]);
 const [adminDisputes,setAdminDisputes]=useState<Dispute[]>([]);
 const [rules,setRules]=useState<Rule[]>([]);
 const [admin,setAdmin]=useState(false);
 const [type,setType]=useState("product");
 const [category,setCategory]=useState("");
 const [rate,setRate]=useState("");
 const [reason,setReason]=useState("quality");
 const [transactionId,setTransactionId]=useState("");
 const [description,setDescription]=useState("");
 const [resolutions,setResolutions]=useState<Record<string,string>>({});
 const [error,setError]=useState("");
 const [message,setMessage]=useState("");
 const [busy,setBusy]=useState(false);
 async function api(path:string,method="GET",body?:unknown) {
  const r=await fetch(API_BASE+path,{method,headers:{Authorization:"Bearer "+session.access_token,...(body!==undefined?{"Content-Type":"application/json"}:{})},...(body!==undefined?{body:JSON.stringify(body)}:{})});
  const data=await r.json().catch(()=>null);if(!r.ok)throw new Error(data?.detail||"VEXION Network request failed.");return data;
 }
 async function refresh() {
  setError("");
  try {
   const [a,d]=await Promise.all([api("/network/finance/assessments/mine"),api("/network/disputes/mine")]);
   setAssessments(a);setDisputes(d);
   try {const [rr,dd]=await Promise.all([api("/network/admin/commission-rules"),api("/network/admin/disputes")]);setRules(rr);setAdminDisputes(dd);setAdmin(true);}
   catch {setAdmin(false);setRules([]);setAdminDisputes([]);}
  } catch(e){setError(e instanceof Error?e.message:"Could not load commercial records.");}
 }
 useEffect(()=>{void refresh();},[session.access_token]);
 async function submit(path:string,body:unknown,success:string) {
  setBusy(true);setError("");setMessage("");
  try {await api(path,"POST",body);setMessage(success);await refresh();}
  catch(e){setError(e instanceof Error?e.message:"Action failed.");}
  finally{setBusy(false);}
 }
 return <section className="network-panel" id="network-commercial">
  <div className="profile-centre-heading"><div><div className="eyebrow">VEXION NETWORK · COMMERCIAL CONTROLS</div><h2>Commissions and disputes</h2><p>Transparent commission assessments and a documented process for resolving buyer-supplier disagreements.</p></div><button type="button" className="network-secondary-button" onClick={()=>void refresh()}>Refresh</button></div>
  {error&&<p className="finance-alert" role="alert">{error}</p>}{message&&<p className="finance-success" role="status">{message}</p>}
  <div className="finance-form"><div className="recruitment-card-heading"><div><span className="eyebrow">FINANCIAL TRANSPARENCY</span><h3>Commission assessments</h3></div></div>
   {!assessments.length?<p className="network-empty">Commission assessments appear after a buyer accepts a completed order or service. A rate must be configured before a commission can be calculated.</p>:assessments.map(a=><article className="purchase-order-card" key={a.id}><div className="profile-centre-heading"><div><strong>{a.transaction_reference} · {a.transaction_type}</strong><p>{a.buyer_business_name} ↔ {a.supplier_business_name}</p></div><span className="profile-status">{a.status.replaceAll("_"," ")}</span></div><p>Transaction amount: {a.currency} {Number(a.gross_amount).toFixed(2)}</p><p>Commission rate: {a.commission_percent===null?"Not configured":a.commission_percent+"%"}</p><p>Commission assessment: {a.commission_amount===null?"Not calculated":a.currency+" "+Number(a.commission_amount).toFixed(2)}</p><p>Supplier net (before provider fees/refunds): {a.supplier_net_amount===null?"Not calculated":a.currency+" "+Number(a.supplier_net_amount).toFixed(2)}</p></article>)}
  </div>
  <div className="network-workspace-grid">
   <div className="finance-form"><div className="recruitment-card-heading"><div><span className="eyebrow">CASE MANAGEMENT</span><h3>My disputes</h3></div></div>
    {!disputes.length?<p className="network-empty">No disputes have been opened by either party for your business.</p>:disputes.map(d=><article className="purchase-order-card" key={d.id}><div className="profile-centre-heading"><div><strong>{d.reference} · {d.reason.replaceAll("_"," ")}</strong><p>{d.buyer_business_name} ↔ {d.supplier_business_name}</p></div><span className="profile-status">{d.status.replaceAll("_"," ")}</span></div><p>{d.description}</p>{d.messages.map(m=><p key={m.id}><strong>{m.business_name}:</strong> {m.message}</p>)}{d.resolution&&<p><strong>Resolution:</strong> {d.resolution}</p>}{!["resolved","closed"].includes(d.status)&&<form className="finance-form" onSubmit={e=>{e.preventDefault();const el=(e.currentTarget.elements.namedItem("reply") as HTMLTextAreaElement);void submit("/network/disputes/"+d.id+"/messages",{message:el.value},"Dispute response sent.");}}><label>Add a case message<textarea name="reply" required minLength={2} maxLength={4000}/></label><button className="network-secondary-button" disabled={busy}>Send response</button></form>}</article>)}
   </div>
   <div className="finance-form"><div className="recruitment-card-heading"><div><span className="eyebrow">OPEN A CASE</span><h3>Raise a dispute</h3></div></div>
    <form className="finance-form" onSubmit={e=>{e.preventDefault();void submit("/network/disputes",{transaction_type:type,transaction_id:transactionId,reason,description},"Dispute opened. Both parties can now respond.");setDescription("");setTransactionId("");}}>
     <label>Transaction type<select value={type} onChange={e=>setType(e.target.value)}><option value="product">Product order</option><option value="service">Service booking</option></select></label>
     <label>Transaction ID<input required minLength={36} maxLength={36} value={transactionId} onChange={e=>setTransactionId(e.target.value)} placeholder="Paste the order or booking ID"/></label>
     <label>Reason<select value={reason} onChange={e=>setReason(e.target.value)}>{["quality","quantity","damaged_goods","late_delivery","non_delivery","service_not_completed","scope_disagreement","payment","other"].map(x=><option key={x} value={x}>{x.replaceAll("_"," ")}</option>)}</select></label>
     <label>Describe the issue<textarea required minLength={20} maxLength={5000} value={description} onChange={e=>setDescription(e.target.value)} placeholder="Explain what happened and what resolution you are requesting."/></label>
     <button className="auth-submit" disabled={busy}>Open dispute</button>
    </form>
   </div>
  </div>
  {admin&&<div className="finance-form"><div className="recruitment-card-heading"><div><span className="eyebrow">RESTRICTED · FINANCE ADMIN</span><h3>Commission rules</h3></div></div>
   <form className="finance-form" onSubmit={e=>{e.preventDefault();void submit("/network/admin/commission-rules",{listing_type:type,category:category.trim()||null,rate_bps:Math.round(Number(rate)*100),currency:"ZAR"},"Commission rule saved.");setRate("");}}>
    <label>Transaction type<select value={type} onChange={e=>setType(e.target.value)}><option value="product">Products</option><option value="service">Services</option></select></label>
    <label>Category (leave blank for all categories)<input maxLength={100} value={category} onChange={e=>setCategory(e.target.value)} placeholder="e.g. Construction materials"/></label>
    <label>Commission rate (%)<input type="number" min="0" max="100" step="0.01" required value={rate} onChange={e=>setRate(e.target.value)}/></label>
    <button className="auth-submit" disabled={busy}>Create commission rule</button>
   </form>
   <p className="finance-disclaimer">Rates are configurable, not pre-approved. Existing transaction assessments keep the rate snapshot that applied when they were completed.</p>
   {rules.map(r=><article className="purchase-order-card" key={r.id}><strong>{r.listing_type} · {r.category||"All categories"} · {r.rate_percent}%</strong><p>{r.currency} · {r.active?"Active":"Inactive"}</p></article>)}
   <div className="recruitment-card-heading"><div><span className="eyebrow">ADMIN CASE QUEUE</span><h3>Dispute resolutions</h3></div></div>
   {adminDisputes.filter(d=>!["resolved","closed"].includes(d.status)).map(d=><article className="purchase-order-card" key={d.id}><strong>{d.reference} · {d.reason.replaceAll("_"," ")}</strong><p>{d.description}</p><label>Resolution note<textarea minLength={20} maxLength={5000} value={resolutions[d.id]||""} onChange={e=>setResolutions(v=>({...v,[d.id]:e.target.value}))}/></label><button className="network-primary-button" disabled={busy||(resolutions[d.id]||"").trim().length<20} onClick={()=>void submit("/network/admin/disputes/"+d.id+"/resolve",{resolution:resolutions[d.id]},"Dispute resolution recorded. No refund or payout is executed by this action.")}>Record resolution</button></article>)}
  </div>}
  <p className="finance-disclaimer">Important: these are commission calculations and dispute records only. VEXION has not yet collected buyer funds, processed refunds, made supplier payouts or booked commission revenue. Payment integration remains disabled.</p>
 </section>;
}
