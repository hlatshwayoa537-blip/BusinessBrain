import { useEffect, useState } from "react";
import type { FormEvent } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";
type Session = { access_token: string; business: { name: string } };
type SupplierProfile = {
  id: string; supplier_type: "products" | "services" | "both"; legal_name: string;
  registration_number?: string | null; tax_number?: string | null; contact_name: string;
  contact_email: string; contact_phone: string; service_regions: string[];
  verification_status: string; verification_note?: string | null;
};
type Listing = {
  id: string; listing_type: "product" | "service"; title: string; description: string;
  category: string; currency: string; pricing_model: string; unit_label?: string | null;
  unit_price?: string | null; minimum_quantity?: string | null; availability_status: string;
  service_area?: string | null; lead_time?: string | null; status: string; moderation_note?: string | null; business_name?: string | null;
};
const blankProfile = {supplier_type:"both",legal_name:"",registration_number:"",tax_number:"",contact_name:"",contact_email:"",contact_phone:"",service_regions:"KwaZulu-Natal"};
const blankListing = {listing_type:"product",title:"",description:"",category:"",industry_tags:"",currency:"ZAR",pricing_model:"per_unit",unit_label:"unit",unit_price:"",minimum_quantity:"1",availability_status:"available",service_area:"",lead_time:""};

export default function NetworkCatalogWorkspace({session}:{session:Session}) {
  const [profile,setProfile]=useState<SupplierProfile|null>(null);
  const [profileForm,setProfileForm]=useState(blankProfile);
  const [listings,setListings]=useState<Listing[]>([]);
  const [publicListings,setPublicListings]=useState<Listing[]>([]);
  const [draft,setDraft]=useState(blankListing);
  const [query,setQuery]=useState("");
  const [typeFilter,setTypeFilter]=useState("all");
  const [reviewSuppliers,setReviewSuppliers]=useState<any[]>([]);
  const [reviewListings,setReviewListings]=useState<Listing[]>([]);
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  const [busy,setBusy]=useState(false);
  const [reviewOpen,setReviewOpen]=useState(false);
  async function request(path:string,method="GET",body?:unknown) {
    const response=await fetch(API_BASE+path,{method,headers:{Authorization:"Bearer "+session.access_token,...(body?{"Content-Type":"application/json"}:{})},...(body?{body:JSON.stringify(body)}:{})});
    const data=await response.json().catch(()=>null);
    if(!response.ok)throw new Error(data?.detail||"VEXION Network request failed.");
    return data;
  }
  async function refresh() {
    setError("");
    try {
      const [p,m]=await Promise.all([request("/network/supplier-profile"),request("/network/listings/mine")]);
      setProfile(p);
      setListings(m);
      if(p)setProfileForm({supplier_type:p.supplier_type,legal_name:p.legal_name,registration_number:p.registration_number||"",tax_number:p.tax_number||"",contact_name:p.contact_name,contact_email:p.contact_email,contact_phone:p.contact_phone,service_regions:p.service_regions.join(", ")});
    } catch(e){setError(e instanceof Error?e.message:"Could not load supplier workspace.");}
  }
  async function search() {
    setError("");
    try {const params=new URLSearchParams();if(query.trim())params.set("q",query.trim());if(typeFilter!=="all")params.set("listing_type",typeFilter);setPublicListings(await request("/network/listings?"+params.toString()) as Listing[]);}
    catch(e){setError(e instanceof Error?e.message:"Marketplace search failed.");}
  }
  useEffect(()=>{void refresh();void search();},[session.access_token]);
  async function saveProfile(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();setBusy(true);setError("");setMessage("");
    try {
      const saved=await request("/network/supplier-profile","PUT",{...profileForm,service_regions:profileForm.service_regions.split(",").map(x=>x.trim()).filter(Boolean)}) as SupplierProfile;
      setProfile(saved);setMessage("Supplier profile saved. Submit it for verification when the details are ready.");
    } catch(e){setError(e instanceof Error?e.message:"Supplier profile could not be saved.");}
    finally{setBusy(false);}
  }
  async function submitProfile() {
    setBusy(true);setError("");setMessage("");
    try {const updated=await request("/network/supplier-profile/submit","POST") as SupplierProfile;setProfile(updated);setMessage("Supplier profile submitted for review.");}
    catch(e){setError(e instanceof Error?e.message:"Supplier profile could not be submitted.");}
    finally{setBusy(false);}
  }
  async function createListing(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();setBusy(true);setError("");setMessage("");
    try {
      const body={...draft,industry_tags:draft.industry_tags.split(",").map(x=>x.trim()).filter(Boolean),unit_price:draft.pricing_model==="quote_required"?null:draft.unit_price,minimum_quantity:draft.listing_type==="product"?draft.minimum_quantity:null,service_area:draft.listing_type==="service"?draft.service_area:null};
      await request("/network/listings","POST",body);
      setMessage("Listing saved as a draft. Submit it for moderation when ready.");
      setDraft(blankListing);await refresh();
    } catch(e){setError(e instanceof Error?e.message:"Listing could not be created.");}
    finally{setBusy(false);}
  }
  async function submitListing(id:string) {
    setBusy(true);setError("");setMessage("");
    try {await request("/network/listings/"+id+"/submit","POST");setMessage("Listing submitted for moderation.");await refresh();}
    catch(e){setError(e instanceof Error?e.message:"Listing could not be submitted.");}
    finally{setBusy(false);}
  }
  async function loadReviewQueue() {
    setError("");
    try {
      const [s,l]=await Promise.all([request("/network/admin/suppliers/pending"),request("/network/admin/listings/pending")]);
      setReviewSuppliers(s);setReviewListings(l);setReviewOpen(true);
    } catch(e){setError(e instanceof Error?e.message:"Reviewer access is not configured for this account.");}
  }
  async function decide(path:string,decision:"approve"|"reject") {
    setBusy(true);setError("");setMessage("");
    try {await request(path,"POST",{decision});setMessage("Review decision saved.");await loadReviewQueue();await refresh();}
    catch(e){setError(e instanceof Error?e.message:"Review decision failed.");}
    finally{setBusy(false);}
  }
  const statusLabel=(value:string)=>value.replaceAll("_"," ");
  const money=(row:Listing)=>row.unit_price?row.currency+" "+Number(row.unit_price).toLocaleString("en-ZA",{minimumFractionDigits:2,maximumFractionDigits:2}):"Request a quotation";
  return <section className="network-panel" id="network-marketplace">
    <div className="profile-centre-heading"><div><div className="eyebrow">VEXION NETWORK · MARKETPLACE</div><h2>Connect your business to buyers and suppliers.</h2><p>Register as a supplier, publish products or professional services, and discover verified offers from other businesses.</p></div><span className="profile-status">Products & services</span></div>
    {error&&<p className="finance-alert" role="alert">{error}</p>}{message&&<p className="finance-success" role="status">{message}</p>}
    <div className="network-workspace-grid">
      <form className="finance-form" onSubmit={saveProfile}>
        <div className="recruitment-card-heading"><div><span className="eyebrow">SUPPLIER ONBOARDING</span><h3>Your supplier profile</h3></div></div>
        <p className="finance-disclaimer">Basic supplier registration is free. Your profile is not described as verified until a VEXION reviewer checks it.</p>
        <label>Supplier type<select value={profileForm.supplier_type} onChange={e=>setProfileForm(v=>({...v,supplier_type:e.target.value as any}))}><option value="both">Products and services</option><option value="products">Products only</option><option value="services">Services only</option></select></label>
        <label>Registered / legal business name<input required minLength={2} maxLength={200} value={profileForm.legal_name} onChange={e=>setProfileForm(v=>({...v,legal_name:e.target.value}))}/></label>
        <label>Company registration number (optional)<input maxLength={100} value={profileForm.registration_number||""} onChange={e=>setProfileForm(v=>({...v,registration_number:e.target.value}))}/></label>
        <label>Tax number (optional)<input maxLength={100} value={profileForm.tax_number||""} onChange={e=>setProfileForm(v=>({...v,tax_number:e.target.value}))}/></label>
        <label>Contact person<input required minLength={2} maxLength={160} value={profileForm.contact_name} onChange={e=>setProfileForm(v=>({...v,contact_name:e.target.value}))}/></label>
        <label>Business contact email<input required type="email" maxLength={320} value={profileForm.contact_email} onChange={e=>setProfileForm(v=>({...v,contact_email:e.target.value}))}/></label>
        <label>Business contact phone<input required minLength={7} maxLength={40} value={profileForm.contact_phone} onChange={e=>setProfileForm(v=>({...v,contact_phone:e.target.value}))}/></label>
        <label>Service / delivery regions (comma separated)<input value={profileForm.service_regions} onChange={e=>setProfileForm(v=>({...v,service_regions:e.target.value}))} placeholder="KwaZulu-Natal, Gauteng"/></label>
        <button className="auth-submit" disabled={busy}>{busy?"Saving…":"Save supplier profile"}</button>
        <div className="profile-centre-heading"><span className="profile-status">{profile?statusLabel(profile.verification_status):"Not registered"}</span><button type="button" className="network-primary-button" disabled={busy||!profile||profile.verification_status==="verified"} onClick={()=>void submitProfile()}>Submit for verification</button></div>
        {profile?.verification_note&&<p className="finance-alert">{profile.verification_note}</p>}
      </form>
      <div className="finance-form">
        <div className="recruitment-card-heading"><div><span className="eyebrow">CREATE A LISTING</span><h3>Offer products or services</h3></div></div>
        {!profile||profile.verification_status!=="verified"?<p className="network-empty">Supplier verification is required before marketplace listings can be submitted.</p>:<form className="finance-form" onSubmit={createListing}>
          <label>Listing type<select value={draft.listing_type} onChange={e=>setDraft(v=>({...v,listing_type:e.target.value as any,pricing_model:e.target.value==="product"?"per_unit":"quote_required",unit_price:e.target.value==="product"?v.unit_price:""}))}><option value="product">Physical product</option><option value="service">Professional service</option></select></label>
          <label>Title<input required minLength={3} maxLength={180} value={draft.title} onChange={e=>setDraft(v=>({...v,title:e.target.value}))} placeholder={draft.listing_type==="product"?"e.g. Bulk cement supply":"e.g. Commercial electrical maintenance"}/></label>
          <label>Description<textarea required minLength={20} maxLength={6000} value={draft.description} onChange={e=>setDraft(v=>({...v,description:e.target.value}))}/></label>
          <label>Category<input required minLength={2} maxLength={100} value={draft.category} onChange={e=>setDraft(v=>({...v,category:e.target.value}))} placeholder="Construction, agriculture, IT…"/></label>
          <label>Industry tags<input value={draft.industry_tags} onChange={e=>setDraft(v=>({...v,industry_tags:e.target.value}))} placeholder="wholesale, retail, construction"/></label>
          <label>Pricing model<select value={draft.pricing_model} onChange={e=>setDraft(v=>({...v,pricing_model:e.target.value,unit_price:e.target.value==="quote_required"?"":v.unit_price}))}><option value="per_unit">Per unit</option><option value="fixed">Fixed price</option><option value="hourly">Hourly</option><option value="daily">Daily</option><option value="quote_required">Request a quote</option></select></label>
          {draft.pricing_model!=="quote_required"&&<label>Price (ZAR)<input required type="number" min="0.01" step="0.01" value={draft.unit_price} onChange={e=>setDraft(v=>({...v,unit_price:e.target.value}))}/></label>}
          {draft.listing_type==="product"&&<><label>Unit label<input maxLength={40} value={draft.unit_label} onChange={e=>setDraft(v=>({...v,unit_label:e.target.value}))} placeholder="bag, box, tonne"/></label><label>Minimum order quantity<input type="number" min="0.001" step="0.001" value={draft.minimum_quantity} onChange={e=>setDraft(v=>({...v,minimum_quantity:e.target.value}))}/></label></>}
          {draft.listing_type==="service"&&<label>Service area<input maxLength={240} value={draft.service_area} onChange={e=>setDraft(v=>({...v,service_area:e.target.value}))} placeholder="e.g. KwaZulu-Natal"/></label>}
          <label>Availability<select value={draft.availability_status} onChange={e=>setDraft(v=>({...v,availability_status:e.target.value}))}><option value="available">Available</option><option value="limited">Limited availability</option><option value="quote_required">Confirm by quotation</option><option value="temporarily_unavailable">Temporarily unavailable</option></select></label>
          <label>Lead time<input maxLength={120} value={draft.lead_time} onChange={e=>setDraft(v=>({...v,lead_time:e.target.value}))} placeholder="e.g. 3-5 business days"/></label>
          <button className="auth-submit" disabled={busy}>{busy?"Saving…":"Save listing draft"}</button>
        </form>}
      </div>
    </div>
    <div className="finance-form">
      <div className="recruitment-card-heading"><div><span className="eyebrow">YOUR CATALOGUE</span><h3>My product and service listings</h3></div><button className="network-secondary-button" type="button" onClick={()=>void refresh()}>Refresh</button></div>
      {!listings.length?<p className="network-empty">Your listings will appear here after you create them.</p>:listings.map(row=><article className="purchase-order-card" key={row.id}><div className="profile-centre-heading"><div><strong>{row.title}</strong><p>{row.listing_type} · {row.category} · {money(row)}</p></div><span className="profile-status">{statusLabel(row.status)}</span></div>{row.status==="draft"||row.status==="rejected"?<button className="network-primary-button" type="button" disabled={busy} onClick={()=>void submitListing(row.id)}>Submit for review</button>:null}{row.moderation_note&&<p className="finance-alert">{row.moderation_note}</p>}</article>)}
    </div>
    <div className="finance-form">
      <div className="recruitment-card-heading"><div><span className="eyebrow">MARKETPLACE DISCOVERY</span><h3>Browse verified listings</h3></div></div>
      <form className="directory-search" onSubmit={e=>{e.preventDefault();void search();}}><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search products, services or suppliers"/><select value={typeFilter} onChange={e=>setTypeFilter(e.target.value)}><option value="all">Products & services</option><option value="product">Products</option><option value="service">Services</option></select><button className="network-primary-button">Search</button></form>
      {!publicListings.length?<p className="network-empty">No published supplier listings match this search yet.</p>:<div className="directory-grid">{publicListings.map(row=><article className="directory-card" key={row.id}><div className="directory-card-head"><div className="directory-logo">V</div><div><h3>{row.title}</h3><span>{row.business_name} · {row.category}</span></div></div><p>{row.description}</p><p className="directory-meta">{money(row)} · {statusLabel(row.availability_status)}{row.lead_time?" · "+row.lead_time:""}</p>{row.service_area&&<p className="directory-meta">Service area: {row.service_area}</p>}</article>)}</div>}
    </div>
    <div className="profile-centre-heading"><span className="finance-disclaimer">Marketplace supplier review is a separate control from the opt-in public business directory.</span><button className="network-secondary-button" type="button" onClick={()=>void loadReviewQueue()}>Reviewer queue</button></div>
    {reviewOpen&&<div className="finance-form"><div className="profile-centre-heading"><h3>Supplier verification queue</h3><button type="button" className="network-secondary-button" onClick={()=>setReviewOpen(false)}>Close</button></div>{reviewSuppliers.map(row=><article className="purchase-order-card" key={row.id}><strong>{row.business_name} · {row.legal_name}</strong><p>{row.contact_name} · {row.contact_email} · {row.contact_phone}</p><div className="pos-actions"><button type="button" className="network-primary-button" disabled={busy} onClick={()=>void decide("/network/admin/suppliers/"+row.id+"/decision","approve")}>Verify supplier</button><button type="button" className="network-secondary-button" disabled={busy} onClick={()=>void decide("/network/admin/suppliers/"+row.id+"/decision","reject")}>Reject</button></div></article>)}<h3>Listing moderation queue</h3>{reviewListings.map(row=><article className="purchase-order-card" key={row.id}><strong>{row.business_name} · {row.title}</strong><p>{row.listing_type} · {row.category} · {row.description}</p><div className="pos-actions"><button type="button" className="network-primary-button" disabled={busy} onClick={()=>void decide("/network/admin/listings/"+row.id+"/decision","approve")}>Publish</button><button type="button" className="network-secondary-button" disabled={busy} onClick={()=>void decide("/network/admin/listings/"+row.id+"/decision","reject")}>Reject</button></div></article>)}</div>}
  </section>;
}
