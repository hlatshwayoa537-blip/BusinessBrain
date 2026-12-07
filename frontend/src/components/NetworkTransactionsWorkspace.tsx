import { useEffect, useState } from "react";
import type { FormEvent } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";
type Session = { access_token: string };
type Listing = { id:string; listing_type:"product"|"service"; title:string; description:string; category:string; currency:string; unit_price:string|null; minimum_quantity:string|null; availability_status:string; business_name:string|null; pricing_model:string };
type RequestRow = { id:string; reference:string; listing_id:string; listing_title:string; request_type:"product"|"service"; buyer_business_name:string; supplier_business_name:string; quantity:string; description:string; required_by:string|null; fulfilment_location:string|null; status:string };
type Quote = { id:string; reference:string; request_id:string; supplier_business_name:string; currency:string; quantity:string; unit_price:string; total_amount:string; notes:string|null; proposed_start_at:string|null; valid_until:string; status:string };
type Order = { id:string; reference:string; buyer_business_name:string; supplier_business_name:string; quantity:string; currency:string; total_amount:string; status:string; my_role:"buyer"|"supplier"; dispatch_reference:string|null };
type Booking = { id:string; reference:string; buyer_business_name:string; supplier_business_name:string; quantity:string; currency:string; total_amount:string; status:string; my_role:"buyer"|"supplier"; scheduled_start_at:string };
const localInput=(days:number)=>{const d=new Date(Date.now()+days*86400000);d.setMinutes(d.getMinutes()-d.getTimezoneOffset());return d.toISOString().slice(0,16);};
const label=(s:string)=>s.replaceAll("_"," ");
const money=(currency:string,value:string)=>currency+" "+Number(value).toLocaleString("en-ZA",{minimumFractionDigits:2,maximumFractionDigits:2});

export default function NetworkTransactionsWorkspace({session}:{session:Session}) {
  const [listings,setListings]=useState<Listing[]>([]);
  const [requests,setRequests]=useState<RequestRow[]>([]);
  const [inbox,setInbox]=useState<RequestRow[]>([]);
  const [quotes,setQuotes]=useState<Record<string,Quote[]>>({});
  const [orders,setOrders]=useState<Order[]>([]);
  const [bookings,setBookings]=useState<Booking[]>([]);
  const [selected,setSelected]=useState<Listing|null>(null);
  const [quantity,setQuantity]=useState("1");
  const [description,setDescription]=useState("");
  const [location,setLocation]=useState("");
  const [requiredBy,setRequiredBy]=useState("");
  const [quoteDrafts,setQuoteDrafts]=useState<Record<string,{unit_price:string;valid_until:string;proposed_start_at:string;notes:string}>>({});
  const [dispatchRefs,setDispatchRefs]=useState<Record<string,string>>({});
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  const [busy,setBusy]=useState(false);
  const [expanded,setExpanded]=useState<string|null>(null);
  async function requestApi(path:string,method="GET",body?:unknown) {
    const response=await fetch(API_BASE+path,{method,headers:{Authorization:"Bearer "+session.access_token,...(body!==undefined?{"Content-Type":"application/json"}:{})},...(body!==undefined?{body:JSON.stringify(body)}:{})});
    const data=await response.json().catch(()=>null);
    if(!response.ok)throw new Error(data?.detail||"VEXION Network transaction request failed.");
    return data;
  }
  async function refresh() {
    setError("");
    try {
      const [l,r,i,o,b]=await Promise.all([
        requestApi("/network/listings?limit=100"),requestApi("/network/requests/mine"),
        requestApi("/network/requests/inbox"),requestApi("/network/orders/mine"),requestApi("/network/bookings/mine")
      ]);
      setListings(l);setRequests(r);setInbox(i);setOrders(o);setBookings(b);
    } catch(e){setError(e instanceof Error?e.message:"Could not load marketplace transactions.");}
  }
  useEffect(()=>{void refresh();},[session.access_token]);
  async function createRequest(e:FormEvent) {
    e.preventDefault();if(!selected)return;setBusy(true);setError("");setMessage("");
    try {
      await requestApi("/network/requests","POST",{listing_id:selected.id,quantity,description,fulfilment_location:location||null,required_by:requiredBy||null});
      setSelected(null);setDescription("");setLocation("");setRequiredBy("");setMessage("Request for quotation sent to the supplier.");await refresh();
    } catch(e){setError(e instanceof Error?e.message:"Request could not be sent.");}
    finally{setBusy(false);}
  }
  async function loadQuotes(row:RequestRow) {
    setError("");setExpanded(expanded===row.id?null:row.id);
    if(quotes[row.id])return;
    try {const data=await requestApi("/network/requests/"+row.id+"/quotes");setQuotes(v=>({...v,[row.id]:data}));}
    catch(e){setError(e instanceof Error?e.message:"Could not load quotations.");}
  }
  async function sendQuote(e:FormEvent,row:RequestRow) {
    e.preventDefault();const draft=quoteDrafts[row.id]||{unit_price:"",valid_until:localInput(7),proposed_start_at:localInput(3),notes:""};
    setBusy(true);setError("");setMessage("");
    try {
      await requestApi("/network/requests/"+row.id+"/quotes","POST",{
        unit_price:draft.unit_price,valid_until:new Date(draft.valid_until).toISOString(),
        proposed_start_at:row.request_type==="service"?new Date(draft.proposed_start_at).toISOString():null,
        notes:draft.notes||null
      });
      setMessage("Quotation sent to the buyer.");await refresh();
    } catch(e){setError(e instanceof Error?e.message:"Quotation could not be sent.");}
    finally{setBusy(false);}
  }
  async function decideQuote(q:Quote,decision:"accept"|"decline") {
    setBusy(true);setError("");setMessage("");
    try {
      const result=await requestApi("/network/quotes/"+q.id+"/decision","POST",{decision});
      setMessage(decision==="accept"?"Quotation accepted. The order or service booking has been created.":"Quotation declined.");
      setQuotes(v=>({...v,[q.request_id]:(v[q.request_id]||[]).map(x=>x.id===q.id?{...x,status:decision==="accept"?"accepted":"declined"}:x)}));
      await refresh();
    } catch(e){setError(e instanceof Error?e.message:"Quotation decision failed.");}
    finally{setBusy(false);}
  }
  async function act(path:string,body?:unknown,success="Status updated.") {
    setBusy(true);setError("");setMessage("");
    try {await requestApi(path,"POST",body);setMessage(success);await refresh();}
    catch(e){setError(e instanceof Error?e.message:"Action could not be completed.");}
    finally{setBusy(false);}
  }
  return <section className="network-panel" id="network-transactions">
    <div className="profile-centre-heading"><div><div className="eyebrow">VEXION NETWORK · TRANSACTIONS</div><h2>Requests, quotations and fulfilment</h2><p>Send a request to a supplier, compare their quotation, then track the product order or service booking through acceptance.</p></div><button className="network-secondary-button" type="button" onClick={()=>void refresh()}>Refresh</button></div>
    {error&&<p className="finance-alert" role="alert">{error}</p>}{message&&<p className="finance-success" role="status">{message}</p>}
    <div className="finance-form">
      <div className="recruitment-card-heading"><div><span className="eyebrow">BUYER MARKETPLACE</span><h3>Find a supplier and request a quote</h3></div></div>
      {!listings.length?<p className="network-empty">No published offers are available yet. Verified suppliers must publish listings first.</p>:<div className="directory-grid">{listings.map(row=><article className="directory-card" key={row.id}><div className="directory-card-head"><div className="directory-logo">V</div><div><h3>{row.title}</h3><span>{row.business_name} · {row.category}</span></div></div><p>{row.description}</p><p className="directory-meta">{row.listing_type==="product"?"Product":"Professional service"} · {row.unit_price?money(row.currency,row.unit_price):"Request a quotation"}</p><button className="network-primary-button" type="button" disabled={busy} onClick={()=>{setSelected(row);setQuantity(row.minimum_quantity||"1");}}>Request quotation</button></article>)}</div>}
      {selected&&<form className="finance-form" onSubmit={createRequest}><div className="profile-centre-heading"><h3>Request · {selected.title}</h3><button className="network-secondary-button" type="button" onClick={()=>setSelected(null)}>Close</button></div><label>Quantity<input required type="number" min={selected.minimum_quantity||"0.001"} step="0.001" value={quantity} onChange={e=>setQuantity(e.target.value)}/></label><label>What do you need? <textarea required minLength={10} maxLength={4000} value={description} onChange={e=>setDescription(e.target.value)} placeholder="Describe specifications, scope, delivery requirements or other details."/></label><label>Delivery / service location<input maxLength={500} value={location} onChange={e=>setLocation(e.target.value)} placeholder="Town, province or site address" required={selected.listing_type==="service"}/></label><label>Required by (optional)<input type="date" value={requiredBy} onChange={e=>setRequiredBy(e.target.value)}/></label><button className="auth-submit" disabled={busy}>{busy?"Sending…":"Send request to supplier"}</button></form>}
    </div>
    <div className="network-workspace-grid">
      <div className="finance-form"><div className="recruitment-card-heading"><div><span className="eyebrow">BUYER WORKSPACE</span><h3>My quotation requests</h3></div></div>
        {!requests.length?<p className="network-empty">Your requests will appear here.</p>:requests.map(row=><article className="purchase-order-card" key={row.id}><div className="profile-centre-heading"><div><strong>{row.reference} · {row.listing_title}</strong><p>{row.supplier_business_name} · Qty {row.quantity}</p></div><span className="profile-status">{label(row.status)}</span></div><p>{row.description}</p><button className="network-secondary-button" type="button" onClick={()=>void loadQuotes(row)}>View quotations</button>{expanded===row.id&&<div>{(quotes[row.id]||[]).map(q=><div className="purchase-order-card" key={q.id}><strong>{q.reference} · {money(q.currency,q.total_amount)}</strong><p>Unit price: {money(q.currency,q.unit_price)} · Valid until {new Date(q.valid_until).toLocaleString()}</p>{q.proposed_start_at&&<p>Proposed appointment: {new Date(q.proposed_start_at).toLocaleString()}</p>}{q.notes&&<p>{q.notes}</p>}<span className="profile-status">{label(q.status)}</span>{row.status==="open"&&q.status==="sent"&&<div className="pos-actions"><button className="network-primary-button" type="button" disabled={busy} onClick={()=>void decideQuote(q,"accept")}>Accept quote</button><button className="network-secondary-button" type="button" disabled={busy} onClick={()=>void decideQuote(q,"decline")}>Decline</button></div>}</div>)}</div>}</article>)}
      </div>
      <div className="finance-form"><div className="recruitment-card-heading"><div><span className="eyebrow">SUPPLIER WORKSPACE</span><h3>Incoming quotation requests</h3></div></div>
        {!inbox.length?<p className="network-empty">No buyers have requested quotations from your listings yet.</p>:inbox.map(row=><article className="purchase-order-card" key={row.id}><div className="profile-centre-heading"><div><strong>{row.reference} · {row.listing_title}</strong><p>From {row.buyer_business_name} · Qty {row.quantity}</p></div><span className="profile-status">{label(row.status)}</span></div><p>{row.description}</p>{row.fulfilment_location&&<p>Location: {row.fulfilment_location}</p>}{row.status==="open"&&<form className="finance-form" onSubmit={e=>void sendQuote(e,row)}><label>Unit price (ZAR)<input required type="number" min="0.01" step="0.01" value={(quoteDrafts[row.id]||{unit_price:"",valid_until:localInput(7),proposed_start_at:localInput(3),notes:""}).unit_price} onChange={e=>setQuoteDrafts(v=>({...v,[row.id]:{...(v[row.id]||{unit_price:"",valid_until:localInput(7),proposed_start_at:localInput(3),notes:""}),unit_price:e.target.value}}))}/></label><label>Quotation valid until<input required type="datetime-local" value={(quoteDrafts[row.id]||{unit_price:"",valid_until:localInput(7),proposed_start_at:localInput(3),notes:""}).valid_until} onChange={e=>setQuoteDrafts(v=>({...v,[row.id]:{...(v[row.id]||{unit_price:"",valid_until:localInput(7),proposed_start_at:localInput(3),notes:""}),valid_until:e.target.value}}))}/></label>{row.request_type==="service"&&<label>Proposed service date and time<input required type="datetime-local" value={(quoteDrafts[row.id]||{unit_price:"",valid_until:localInput(7),proposed_start_at:localInput(3),notes:""}).proposed_start_at} onChange={e=>setQuoteDrafts(v=>({...v,[row.id]:{...(v[row.id]||{unit_price:"",valid_until:localInput(7),proposed_start_at:localInput(3),notes:""}),proposed_start_at:e.target.value}}))}/></label>}<label>Notes / scope included<textarea maxLength={3000} value={(quoteDrafts[row.id]||{unit_price:"",valid_until:localInput(7),proposed_start_at:localInput(3),notes:""}).notes} onChange={e=>setQuoteDrafts(v=>({...v,[row.id]:{...(v[row.id]||{unit_price:"",valid_until:localInput(7),proposed_start_at:localInput(3),notes:""}),notes:e.target.value}}))}/></label><button className="network-primary-button" disabled={busy}>Send quotation</button></form>}</article>)}
      </div>
    </div>
    <div className="network-workspace-grid">
      <div className="finance-form"><div className="recruitment-card-heading"><div><span className="eyebrow">PRODUCT FULFILMENT</span><h3>Orders</h3></div></div>{!orders.length?<p className="network-empty">Accepted product quotations become orders here.</p>:orders.map(row=><article className="purchase-order-card" key={row.id}><div className="profile-centre-heading"><div><strong>{row.reference}</strong><p>{row.buyer_business_name} ↔ {row.supplier_business_name}</p><p>{row.quantity} units · {money(row.currency,row.total_amount)}</p></div><span className="profile-status">{label(row.status)}</span></div>{row.my_role==="supplier"&&row.status==="placed"&&<><label>Dispatch / tracking reference<input value={dispatchRefs[row.id]||""} onChange={e=>setDispatchRefs(v=>({...v,[row.id]:e.target.value}))}/></label><button className="network-primary-button" disabled={busy||!(dispatchRefs[row.id]||"").trim()} onClick={()=>void act("/network/orders/"+row.id+"/dispatch",{dispatch_reference:dispatchRefs[row.id]},"Order marked as dispatched.")}>Mark dispatched</button></>}{row.my_role==="buyer"&&row.status==="dispatched"&&<button className="network-primary-button" disabled={busy} onClick={()=>void act("/network/orders/"+row.id+"/confirm-delivery",undefined,"Delivery confirmed. Please accept the order when you have checked the goods.")}>Confirm delivery</button>}{row.my_role==="buyer"&&row.status==="delivered"&&<button className="network-primary-button" disabled={busy} onClick={()=>void act("/network/orders/"+row.id+"/accept",undefined,"Order accepted and marked complete.")}>Accept order</button>}</article>)}</div>
      <div className="finance-form"><div className="recruitment-card-heading"><div><span className="eyebrow">SERVICE FULFILMENT</span><h3>Service bookings</h3></div></div>{!bookings.length?<p className="network-empty">Accepted service quotations become bookings here.</p>:bookings.map(row=><article className="purchase-order-card" key={row.id}><div className="profile-centre-heading"><div><strong>{row.reference}</strong><p>{row.buyer_business_name} ↔ {row.supplier_business_name}</p><p>{new Date(row.scheduled_start_at).toLocaleString()} · {money(row.currency,row.total_amount)}</p></div><span className="profile-status">{label(row.status)}</span></div>{row.my_role==="supplier"&&row.status==="pending_confirmation"&&<button className="network-primary-button" disabled={busy} onClick={()=>void act("/network/bookings/"+row.id+"/confirm",undefined,"Service appointment confirmed.")}>Confirm appointment</button>}{row.my_role==="supplier"&&row.status==="confirmed"&&<button className="network-primary-button" disabled={busy} onClick={()=>void act("/network/bookings/"+row.id+"/complete",undefined,"Service marked complete; awaiting buyer acceptance.")}>Mark service complete</button>}{row.my_role==="buyer"&&row.status==="completed_by_supplier"&&<button className="network-primary-button" disabled={busy} onClick={()=>void act("/network/bookings/"+row.id+"/accept",undefined,"Service accepted and marked complete.")}>Accept completed service</button>}</article>)}</div>
    </div>
    <p className="finance-disclaimer">Transaction status tracking only: this release does not process buyer payments, hold funds, calculate payable commissions, or verify delivery independently. Both parties must record accurate fulfilment updates.</p>
  </section>;
}
