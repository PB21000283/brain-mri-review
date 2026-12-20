import { createClient } from '@supabase/supabase-js';
import { allRows } from './loading.js';
export class Backend {
  constructor(config) {
    this.config = config;
    this.client = createClient(config.supabaseUrl, config.supabasePublishableKey);
    this.demo = false;
  }
  async session() { const {data,error}=await this.client.auth.getSession(); if(error)throw error; return data.session?.user; }
  async login(email,password) { if(!email.includes('@'))email=email.toLowerCase()+'@brain-review.invalid';const {data,error}=await this.client.auth.signInWithPassword({email,password});if(error)throw error;return data.user; }
  async logout() { const {error}=await this.client.auth.signOut({scope:'local'});if(error)throw error; }
  async password(password) { const {error}=await this.client.auth.updateUser({password});if(error)throw error; }
  async load(user) {
    const dataset=this.config.datasetId;
    const [profileResult,questions,reviews]=await Promise.all([
      this.client.from('profiles').select('id,display_name,role,active').eq('id',user.id).single(),
      allRows(options=>this.client.from('questions').select('question_id,review_id,task_code,content,image_path,dataset_id',options).eq('dataset_id',dataset).order('review_id')),
      allRows(options=>this.client.from('reviews').select('*',options).eq('dataset_id',dataset).eq('doctor_id',user.id).order('question_id')),
    ]);
    const {data:profile,error}=profileResult;
    if(error || !profile?.active) throw new Error('账号尚未开通或已停用，请联系管理员。');
    return {profile,questions:questions.map(q=>({...q.content,...q})),reviews};
  }
  async image(question) {
    const {data,error}=await this.client.storage.from('brain-review-private').download(question.image_path);
    if(error)throw error;
    return URL.createObjectURL(data);
  }
  async save(question,payload,status,revision) {
    const {data,error}=await this.client.rpc('save_review',{
      p_dataset_id:this.config.datasetId,p_question_id:question.question_id,p_payload:payload,p_status:status,p_expected_revision:revision,
    });
    if(error)throw error;
    return data;
  }
  async overview() {
    const [reviews,profiles,assignments]=await Promise.all([
      allRows(options=>this.client.from('reviews').select('*',options).eq('dataset_id',this.config.datasetId).order('doctor_id').order('question_id')),
      allRows(options=>this.client.from('profiles').select('id,display_name,role,active',options).order('id')),
      allRows(options=>this.client.from('assignments').select('doctor_id,task_codes,question_ids',options).eq('dataset_id',this.config.datasetId).order('doctor_id')),
    ]);
    return {reviews,profiles,assignments};
  }
  async createDoctor(login,name) {
    const {data,error}=await this.client.functions.invoke('review-admin',{body:{action:'create_doctor',login,name}});
    if(error){let message='创建失败，请检查账号是否已存在';try{message=(await error.context.json()).error||message;}catch{}throw new Error(message);}
    if(data?.error)throw new Error(data.error);
    return data;
  }
}
export class DemoBackend {
  constructor(config) {this.config=config;this.demo=true;this.key=`brain-review:demo:${config.datasetId}`;}
  async session() {return null;}
  async login() {return {id:'demo-doctor'};}
  async logout() {}
  async load() {
    const response=await fetch(this.config.demoDataUrl);
    if(!response.ok)throw new Error('无法加载本地演示题目');
    const questions=await response.json();
    let reviews=[];
    try {reviews=Object.values(JSON.parse(localStorage.getItem(this.key)||'{}'));} catch {throw new Error('本地演示记录损坏，请先导出浏览器存储或清除演示存储。');}
    return {profile:{id:'demo-doctor',display_name:'演示医生',role:'admin',active:true},questions,reviews};
  }
  async image(question) {return new URL(question.image_path,this.config.demoImagesUrl ? new URL(this.config.demoImagesUrl,location.href):location.href).href;}
  async save(question,payload,status,revision) {
    const records=JSON.parse(localStorage.getItem(this.key)||'{}');
    if((records[question.question_id]?.revision||0)!==revision)throw new Error('REVIEW_CONFLICT：其他窗口已保存此题，请先复制未保存内容，再刷新页面。');
    const record={doctor_id:'demo-doctor',dataset_id:this.config.datasetId,question_id:question.question_id,payload,status,revision:revision+1,updated_at:new Date().toISOString()};
    records[question.question_id]=record;
    localStorage.setItem(this.key,JSON.stringify(records));
    return record;
  }
  async overview() {return {reviews:Object.values(JSON.parse(localStorage.getItem(this.key)||'{}')),profiles:[{id:'demo-doctor',display_name:'演示医生'}]};}
}
