from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from functools import wraps
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://landuser:pass@localhost:5433/web3jobs'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Models
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255))
    role = db.Column(db.String(20), default='user')  # user, recruiter, admin
    wallet_address = db.Column(db.String(42), unique=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    profile = db.relationship('UserProfile', backref='user', uselist=False, cascade='all, delete-orphan')
    applications = db.relationship('Application', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    company = db.relationship('Company', backref='recruiter', uselist=False, cascade='all, delete-orphan')

class UserProfile(db.Model):
    __tablename__ = 'user_profiles'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    full_name = db.Column(db.String(100))
    phone = db.Column(db.String(20))
    telegram = db.Column(db.String(50))
    discord = db.Column(db.String(50))
    github = db.Column(db.String(100))
    linkedin = db.Column(db.String(100))
    portfolio_url = db.Column(db.String(200))
    ens_domain = db.Column(db.String(100))
    skills = db.Column(db.Text)  # JSON string
    experience_years = db.Column(db.Integer)
    bio = db.Column(db.Text)
    preferred_tokens = db.Column(db.String(200))  # ETH, USDC, DAI, etc.
    nft_portfolio = db.Column(db.Text)  # JSON array of NFT contract addresses
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Company(db.Model):
    __tablename__ = 'companies'
    id = db.Column(db.Integer, primary_key=True)
    recruiter_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    website = db.Column(db.String(200))
    description = db.Column(db.Text)
    logo_url = db.Column(db.String(200))
    company_type = db.Column(db.String(50))  # startup, dao, protocol, exchange, etc.
    treasury_address = db.Column(db.String(42))
    token_symbol = db.Column(db.String(10))
    founded_year = db.Column(db.Integer)
    team_size = db.Column(db.String(20))
    location = db.Column(db.String(100))
    is_verified = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    jobs = db.relationship('Job', backref='company', lazy='dynamic', cascade='all, delete-orphan')

class Job(db.Model):
    __tablename__ = 'jobs'
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey('companies.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    requirements = db.Column(db.Text)
    responsibilities = db.Column(db.Text)
    
    # Web3 specific fields
    salary_min = db.Column(db.Numeric(10, 2))
    salary_max = db.Column(db.Numeric(10, 2))
    salary_token = db.Column(db.String(10), default='USDC')  # ETH, USDC, DAI, etc.
    salary_usd_equivalent = db.Column(db.Numeric(10, 2))
    
    job_type = db.Column(db.String(50))  # full-time, part-time, contract, dao-contributor
    experience_level = db.Column(db.String(50))  # junior, mid, senior, lead
    location_type = db.Column(db.String(50))  # remote, hybrid, onsite
    location = db.Column(db.String(100))
    
    # Web3 features
    is_dao_job = db.Column(db.Boolean, default=False)
    uses_escrow = db.Column(db.Boolean, default=False)
    escrow_contract = db.Column(db.String(42))
    required_on_chain_proof = db.Column(db.Boolean, default=False)
    
    skills_required = db.Column(db.Text)  # JSON array
    benefits = db.Column(db.Text)
    
    is_active = db.Column(db.Boolean, default=True)
    views_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    applications = db.relationship('Application', backref='job', lazy='dynamic', cascade='all, delete-orphan')

class Application(db.Model):
    __tablename__ = 'applications'
    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey('jobs.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    cover_letter = db.Column(db.Text)
    resume_url = db.Column(db.String(200))
    status = db.Column(db.String(20), default='pending')  # pending, reviewed, interview, accepted, rejected
    recruiter_notes = db.Column(db.Text)
    applied_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Decorators
def recruiter_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role not in ['recruiter', 'admin']:
            flash('Доступ заборонено. Тільки для рекрутерів.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('Доступ заборонено. Тільки для адміністраторів.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# Routes
@app.route('/')
def index():
    jobs = Job.query.filter_by(is_active=True).order_by(Job.created_at.desc()).limit(10).all()
    stats = {
        'total_jobs': Job.query.filter_by(is_active=True).count(),
        'dao_jobs': Job.query.filter_by(is_active=True, is_dao_job=True).count(),
        'companies': Company.query.count()
    }
    return render_template('index.html', jobs=jobs, stats=stats)

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        role = request.form.get('role', 'user')
        wallet = request.form.get('wallet_address')
        
        if User.query.filter_by(email=email).first():
            flash('Email вже зареєстрований.', 'danger')
            return redirect(url_for('register'))
        
        user = User(
            email=email,
            password_hash=generate_password_hash(password, method='pbkdf2:sha256'),
            role=role,
            wallet_address=wallet if wallet else None
        )
        db.session.add(user)
        db.session.commit()
        
        # Create profile
        profile = UserProfile(user_id=user.id)
        db.session.add(profile)
        db.session.commit()
        
        flash('Реєстрація успішна! Увійдіть в систему.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email).first()
        
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page if next_page else url_for('dashboard'))
        else:
            flash('Невірний email або пароль.', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Ви вийшли з системи.', 'info')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'recruiter':
        return redirect(url_for('recruiter_dashboard'))
    elif current_user.role == 'admin':
        return redirect(url_for('admin_dashboard'))
    else:
        applications = Application.query.filter_by(user_id=current_user.id).order_by(Application.applied_at.desc()).all()
        return render_template('user_dashboard.html', applications=applications)

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        profile = current_user.profile
        profile.full_name = request.form.get('full_name')
        profile.phone = request.form.get('phone')
        profile.telegram = request.form.get('telegram')
        profile.discord = request.form.get('discord')
        profile.github = request.form.get('github')
        profile.linkedin = request.form.get('linkedin')
        profile.portfolio_url = request.form.get('portfolio_url')
        profile.ens_domain = request.form.get('ens_domain')
        profile.skills = request.form.get('skills')
        profile.experience_years = request.form.get('experience_years', type=int)
        profile.bio = request.form.get('bio')
        profile.preferred_tokens = request.form.get('preferred_tokens')
        profile.nft_portfolio = request.form.get('nft_portfolio')
        
        db.session.commit()
        flash('Профіль оновлено!', 'success')
        return redirect(url_for('profile'))
    
    return render_template('profile.html', getattr=getattr)

@app.route('/jobs')
def jobs_list():
    page = request.args.get('page', 1, type=int)
    job_type = request.args.get('type')
    token = request.args.get('token')
    is_dao = request.args.get('dao')
    
    query = Job.query.filter_by(is_active=True)
    
    if job_type:
        query = query.filter_by(job_type=job_type)
    if token:
        query = query.filter_by(salary_token=token)
    if is_dao:
        query = query.filter_by(is_dao_job=True)
    
    jobs = query.order_by(Job.created_at.desc()).paginate(page=page, per_page=20, error_out=False)
    return render_template('jobs.html', jobs=jobs)

@app.route('/job/<int:job_id>')
def job_detail(job_id):
    job = Job.query.get_or_404(job_id)
    job.views_count += 1
    db.session.commit()
    
    has_applied = False
    if current_user.is_authenticated:
        has_applied = Application.query.filter_by(job_id=job_id, user_id=current_user.id).first() is not None
    
    return render_template('job_detail.html', job=job, has_applied=has_applied)

@app.route('/job/<int:job_id>/apply', methods=['POST'])
@login_required
def apply_job(job_id):
    if current_user.role != 'user':
        flash('Тільки кандидати можуть подавати заявки.', 'danger')
        return redirect(url_for('job_detail', job_id=job_id))
    
    existing = Application.query.filter_by(job_id=job_id, user_id=current_user.id).first()
    if existing:
        flash('Ви вже подали заявку на цю вакансію.', 'warning')
        return redirect(url_for('job_detail', job_id=job_id))
    
    application = Application(
        job_id=job_id,
        user_id=current_user.id,
        cover_letter=request.form.get('cover_letter'),
        resume_url=request.form.get('resume_url')
    )
    db.session.add(application)
    db.session.commit()
    
    flash('Заявку успішно відправлено!', 'success')
    return redirect(url_for('dashboard'))

# Recruiter Routes
@app.route('/recruiter/dashboard')
@login_required
@recruiter_required
def recruiter_dashboard():
    company = current_user.company
    if not company:
        flash('Спочатку створіть профіль компанії.', 'warning')
        return redirect(url_for('create_company'))
    
    jobs = Job.query.filter_by(company_id=company.id).order_by(Job.created_at.desc()).all()
    
    # Count applications by status
    total_applications = Application.query.join(Job).filter(Job.company_id == company.id).count()
    pending_applications = Application.query.join(Job).filter(
        Job.company_id == company.id,
        Application.status == 'pending'
    ).count()
    
    return render_template('recruiter_dashboard.html', 
                         company=company, 
                         jobs=jobs,
                         total_applications=total_applications,
                         pending_applications=pending_applications)

@app.route('/recruiter/company', methods=['GET', 'POST'])
@login_required
@recruiter_required
def create_company():
    existing = current_user.company
    if existing:
        return redirect(url_for('edit_company'))
    
    if request.method == 'POST':
        company = Company(
            recruiter_id=current_user.id,
            name=request.form.get('name'),
            website=request.form.get('website'),
            description=request.form.get('description'),
            logo_url=request.form.get('logo_url'),
            company_type=request.form.get('company_type'),
            treasury_address=request.form.get('treasury_address'),
            token_symbol=request.form.get('token_symbol'),
            founded_year=request.form.get('founded_year', type=int),
            team_size=request.form.get('team_size'),
            location=request.form.get('location')
        )
        db.session.add(company)
        db.session.commit()
        
        flash('Компанію створено!', 'success')
        return redirect(url_for('recruiter_dashboard'))
    
    return render_template('company_form.html', company=None)

@app.route('/recruiter/company/edit', methods=['GET', 'POST'])
@login_required
@recruiter_required
def edit_company():
    company = current_user.company
    if not company:
        return redirect(url_for('create_company'))
    
    if request.method == 'POST':
        company.name = request.form.get('name')
        company.website = request.form.get('website')
        company.description = request.form.get('description')
        company.logo_url = request.form.get('logo_url')
        company.company_type = request.form.get('company_type')
        company.treasury_address = request.form.get('treasury_address')
        company.token_symbol = request.form.get('token_symbol')
        company.founded_year = request.form.get('founded_year', type=int)
        company.team_size = request.form.get('team_size')
        company.location = request.form.get('location')
        
        db.session.commit()
        flash('Компанію оновлено!', 'success')
        return redirect(url_for('recruiter_dashboard'))
    
    return render_template('company_form.html', company=company)

@app.route('/recruiter/job/create', methods=['GET', 'POST'])
@login_required
@recruiter_required
def create_job():
    company = current_user.company
    if not company:
        flash('Спочатку створіть профіль компанії.', 'warning')
        return redirect(url_for('create_company'))
    
    if request.method == 'POST':
        job = Job(
            company_id=company.id,
            title=request.form.get('title'),
            description=request.form.get('description'),
            requirements=request.form.get('requirements'),
            responsibilities=request.form.get('responsibilities'),
            salary_min=request.form.get('salary_min', type=float),
            salary_max=request.form.get('salary_max', type=float),
            salary_token=request.form.get('salary_token', 'USDC'),
            salary_usd_equivalent=request.form.get('salary_usd_equivalent', type=float),
            job_type=request.form.get('job_type'),
            experience_level=request.form.get('experience_level'),
            location_type=request.form.get('location_type'),
            location=request.form.get('location'),
            is_dao_job='is_dao_job' in request.form,
            uses_escrow='uses_escrow' in request.form,
            escrow_contract=request.form.get('escrow_contract'),
            required_on_chain_proof='required_on_chain_proof' in request.form,
            skills_required=request.form.get('skills_required'),
            benefits=request.form.get('benefits')
        )
        db.session.add(job)
        db.session.commit()
        
        flash('Вакансію створено!', 'success')
        return redirect(url_for('recruiter_dashboard'))
    
    return render_template('job_form.html', job=None)

@app.route('/recruiter/job/<int:job_id>/edit', methods=['GET', 'POST'])
@login_required
@recruiter_required
def edit_job(job_id):
    job = Job.query.get_or_404(job_id)
    
    if job.company.recruiter_id != current_user.id:
        flash('Доступ заборонено.', 'danger')
        return redirect(url_for('recruiter_dashboard'))
    
    if request.method == 'POST':
        job.title = request.form.get('title')
        job.description = request.form.get('description')
        job.requirements = request.form.get('requirements')
        job.responsibilities = request.form.get('responsibilities')
        job.salary_min = request.form.get('salary_min', type=float)
        job.salary_max = request.form.get('salary_max', type=float)
        job.salary_token = request.form.get('salary_token')
        job.salary_usd_equivalent = request.form.get('salary_usd_equivalent', type=float)
        job.job_type = request.form.get('job_type')
        job.experience_level = request.form.get('experience_level')
        job.location_type = request.form.get('location_type')
        job.location = request.form.get('location')
        job.is_dao_job = 'is_dao_job' in request.form
        job.uses_escrow = 'uses_escrow' in request.form
        job.escrow_contract = request.form.get('escrow_contract')
        job.required_on_chain_proof = 'required_on_chain_proof' in request.form
        job.skills_required = request.form.get('skills_required')
        job.benefits = request.form.get('benefits')
        job.is_active = 'is_active' in request.form
        
        db.session.commit()
        flash('Вакансію оновлено!', 'success')
        return redirect(url_for('recruiter_dashboard'))
    
    return render_template('job_form.html', job=job)

@app.route('/recruiter/job/<int:job_id>/applications')
@login_required
@recruiter_required
def job_applications(job_id):
    job = Job.query.get_or_404(job_id)
    
    if job.company.recruiter_id != current_user.id:
        flash('Доступ заборонено.', 'danger')
        return redirect(url_for('recruiter_dashboard'))
    
    applications = Application.query.filter_by(job_id=job_id).order_by(Application.applied_at.desc()).all()
    return render_template('job_applications.html', job=job, applications=applications)

@app.route('/recruiter/application/<int:app_id>/update', methods=['POST'])
@login_required
@recruiter_required
def update_application(app_id):
    application = Application.query.get_or_404(app_id)
    
    if application.job.company.recruiter_id != current_user.id:
        flash('Доступ заборонено.', 'danger')
        return redirect(url_for('recruiter_dashboard'))
    
    application.status = request.form.get('status')
    application.recruiter_notes = request.form.get('recruiter_notes')
    db.session.commit()
    
    flash('Статус заявки оновлено!', 'success')
    return redirect(url_for('job_applications', job_id=application.job_id))

# Admin Routes
@app.route('/admin/dashboard')
@login_required
@admin_required
def admin_dashboard():
    total_users = User.query.count()
    total_companies = Company.query.count()
    total_jobs = Job.query.count()
    total_applications = Application.query.count()
    
    recent_users = User.query.order_by(User.created_at.desc()).limit(5).all()
    pending_companies = Company.query.filter_by(is_verified=False).all()
    
    return render_template('admin_dashboard.html',
                         total_users=total_users,
                         total_companies=total_companies,
                         total_jobs=total_jobs,
                         total_applications=total_applications,
                         recent_users=recent_users,
                         pending_companies=pending_companies)

@app.route('/admin/verify-company/<int:company_id>', methods=['POST'])
@login_required
@admin_required
def verify_company(company_id):
    company = Company.query.get_or_404(company_id)
    company.is_verified = True
    db.session.commit()
    flash(f'Компанію {company.name} верифіковано!', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/users')
@login_required
@admin_required
def admin_users():
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template('admin_users.html', users=users)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Create admin user if not exists
        admin = User.query.filter_by(email='admin@web3jobs.com').first()
        if not admin:
            admin = User(
                email='admin@web3jobs.com',
                password_hash=generate_password_hash('admin123', method='pbkdf2:sha256'),
                role='admin'
            )
            db.session.add(admin)
            db.session.commit()
            print('Admin user created: admin@web3jobs.com / admin123')
    
    app.run(debug=True)