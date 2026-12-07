import { useEffect, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";
type Session = { access_token: string };
type Counts = { businesses:number; supplier_profiles:number; suppliers_pending:number; suppliers_verified:number; listings_pending:number; listings_published:number; requests_open:number; orders_active:number; bookings_active:number; disputes_open:number };
type Review = { id:string; business_id:string; business_name:string|null; legal_name?:string|null; verification_status?:string; title?:string; listing_type?:string; category?:string; created_at?:string; updated_at?:string; submitted_at?:string|null };
type Dispute = { id:string; order_id:string|null; booking_id:string|null; reason:string; status:string; description:string; created_at:string };
type ActivityRow = { id:string; reference:string; status:string; currency:string; total_amount:string; created_at?:string; scheduled_start_at?:string };
type Overview = { counts:Counts; supplier_reviews:Review[]; listing_reviews:Review[]; open_disputes:Dispute[]; recent_orders:ActivityRow[]; recent_bookings:ActivityRow[]; payment_status:string; financial_note:string };
const emptyCounts:Counts={businesses:0,supplier_profiles:0,suppliers_pending:0,suppliers_verified:0,listings_pending:0,listings_published:0,requests_open:0,orders_active:0,bookings_active:0,disputes_open:0};
const date=(value?:string|null)=>value?new Date(value).toLocaleString("en-ZA",{dateStyle:"medium",timeStyle:"short"}):"—";
const money=(currency:string,value:string)=>currency+" "+Number(value).toLocaleString("en-ZA",{minimumFractionDigits:2,maximumFractionDigits:2});
const label=(value:string)=>value.replaceAll("_"," ");

export default function NetworkOperationsWorkspace({session}:{session:Session}) {
 const [data,setData]=useState<Overview|null>(null);
 const [loading,setLoading]=useState(true);
 const [error,setError]=useState("");
 const [forbidden,setForbidden]=useState(false);
 async function load(){
  setLoading(true);setError("");setForbidden(false);
  try{
   const response=await fetch(API_BASE+"/network/admin/operations/overview",{headers:{Authorization:"Bearer "+session.access_token}});
   const body=await response.json().catch(()=>({detail:"The server returned an unreadable response."}));
   if(response.status===403){setForbidden(true);throw new Error(body.detail||"This account is not authorised for platform operations.");}
   if(!response.ok)throw new Error(body.detail||"Marketplace operations could not be loaded.");
   setData(body as Overview);
  }catch(e){setError(e instanceof Error?e.message:"Marketplace operations could not be loaded.");}
  finally{setLoading(false);}
 }
 useEffect(()=>{void load();},[session.access_token]);
 const cards=[
  ["Businesses",data?.counts.businesses??0,"Registered on VEXION"],
  ["Verified suppliers",data?.counts.suppliers_verified??0,(data?.counts.suppliers_pending??0)+" awaiting review"],
  ["Listings published",data?.counts.listings_published??0,(data?.counts.listings_pending??0)+" awaiting moderation"],
  ["Open requests",data?.counts.requests_open??0,"Requests for quotation"],
  ["Active orders",data?.counts.orders_active??0,"Awaiting fulfilment or acceptance"],
  ["Active bookings",data?.counts.bookings_active??0,"Service appointments"],
  ["Open disputes",data?.counts.disputes_open??0,"Require review"],
  ["Supplier profiles",data?.counts.supplier_profiles??0,"Submitted supplier profiles"]
 ];
 return <section className="network-operations-panel" id="network-operations">
  <div className="network-operations-heading"><div><div className="eyebrow">VEXION NETWORK · PLATFORM ADMINISTRATION</div><h2>Marketplace Operations Centre</h2><p>Monitor supplier onboarding, listings, purchasing activity and disputes across the network.</p></div><button className="network-secondary-button" type="button" onClick={()=>void load()} disabled={loading}>{loading?"Refreshing…":"Refresh overview"}</button></div>
  {loading&&<div className="network-operations-state">Loading marketplace operations…</div>}
  {!loading&&forbidden&&<div className="network-operations-state"><strong>Restricted administrator area</strong><p>Your account is signed in, but it has not been authorised as a VEXION Network platform administrator. Access is controlled by the server; ordinary business owners cannot view platform-wide records.</p><small>Administrator access must be configured securely in the API environment.</small></div>}
  {!loading&&error&&!forbidden&&<div className="network-operations-error" role="alert">{error}</div>}
  {!loading&&data&&<>
   <div className="network-operations-cards">{cards.map(([title,value,detail])=><article className="network-operations-card" key={String(title)}><span>{title}</span><strong>{Number(value).toLocaleString("en-ZA")}</strong><small>{detail}</small></article>)}</div>
   <div className="network-operations-grid">
    <article className="network-operations-box"><div className="network-operations-box-head"><div><span className="eyebrow">SUPPLIER ONBOARDING</span><h3>Applications awaiting review</h3></div><b>{data.supplier_reviews.length}</b></div>{data.supplier_reviews.length?data.supplier_reviews.map(row=><div className="network-operations-row" key={row.id}><div><strong>{row.business_name||row.legal_name||"Supplier business"}</strong><small>Submitted {date(row.submitted_at)}</small></div><span className="network-operations-status pending">Pending</span></div>):<p className="network-operations-empty">No supplier applications currently awaiting review.</p>}</article>
    <article className="network-operations-box"><div className="network-operations-box-head"><div><span className="eyebrow">LISTING MODERATION</span><h3>Products and services</h3></div><b>{data.listing_reviews.length}</b></div>{data.listing_reviews.length?data.listing_reviews.map(row=><div className="network-operations-row" key={row.id}><div><strong>{row.title}</strong><small>{row.business_name} · {row.category} · {label(row.listing_type||"listing")}</small></div><span className="network-operations-status pending">Review</span></div>):<p className="network-operations-empty">No listings currently awaiting moderation.</p>}</article>
    <article className="network-operations-box"><div className="network-operations-box-head"><div><span className="eyebrow">BUYER PROTECTION</span><h3>Open disputes</h3></div><b>{data.open_disputes.length}</b></div>{data.open_disputes.length?data.open_disputes.map(row=><div className="network-operations-row" key={row.id}><div><strong>{label(row.reason)}</strong><small>{row.description} · {date(row.created_at)}</small></div><span className="network-operations-status warning">{label(row.status)}</span></div>):<p className="network-operations-empty">No open disputes. Dispute handling remains available as cases arise.</p>}</article>
    <article className="network-operations-box"><div className="network-operations-box-head"><div><span className="eyebrow">FULFILMENT MONITOR</span><h3>Recent product orders</h3></div><b>{data.recent_orders.length}</b></div>{data.recent_orders.length?data.recent_orders.map(row=><div className="network-operations-row" key={row.id}><div><strong>{row.reference}</strong><small>{money(row.currency,row.total_amount)} · {date(row.created_at)}</small></div><span className="network-operations-status">{label(row.status)}</span></div>):<p className="network-operations-empty">No product orders recorded yet.</p>}</article>
    <article className="network-operations-box"><div className="network-operations-box-head"><div><span className="eyebrow">SERVICE FULFILMENT</span><h3>Recent service bookings</h3></div><b>{data.recent_bookings.length}</b></div>{data.recent_bookings.length?data.recent_bookings.map(row=><div className="network-operations-row" key={row.id}><div><strong>{row.reference}</strong><small>{money(row.currency,row.total_amount)} · {date(row.scheduled_start_at)}</small></div><span className="network-operations-status">{label(row.status)}</span></div>):<p className="network-operations-empty">No service bookings recorded yet.</p>}</article>
   </div>
   <div className="network-operations-finance"><strong>Commission and payments</strong><span>Provider status: {label(data.payment_status)}</span><p>{data.financial_note}</p></div>
  </>}
 </section>;
}
