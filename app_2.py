import streamlit as st
import pandas as pd
import sqlite3
from datetime import datetime, timedelta
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Page config
st.set_page_config(
    page_title="IT Ticket Management System",
    page_icon="🎫",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for professional styling
st.markdown("""
    <style>
    .main {
        padding: 0rem 1rem;
    }
    .stAlert {
        padding: 1rem;
        border-radius: 0.5rem;
    }
    .metric-card {
        background-color: #f8f9fa;
        padding: 1.5rem;
        border-radius: 0.5rem;
        border-left: 4px solid #0066cc;
    }
    .sla-breach {
        background-color: #fee;
        border-left-color: #dc3545;
    }
    .sla-warning {
        background-color: #fff3cd;
        border-left-color: #ffc107;
    }
    .sla-ok {
        background-color: #d4edda;
        border-left-color: #28a745;
    }
    h1 {
        color: #1e3a8a;
        padding-bottom: 1rem;
        border-bottom: 3px solid #3b82f6;
    }
    h2 {
        color: #1e40af;
        margin-top: 2rem;
    }
    .dataframe {
        font-size: 0.9rem;
    }
    </style>
""", unsafe_allow_html=True)

# Database initialization
def init_db():
    conn = sqlite3.connect('it_tickets.db')
    c = conn.cursor()
    
    # Tickets table
    c.execute('''CREATE TABLE IF NOT EXISTS tickets
                 (ticket_id TEXT PRIMARY KEY,
                  customer_name TEXT,
                  customer_email TEXT,
                  customer_company TEXT,
                  title TEXT,
                  description TEXT,
                  category TEXT,
                  priority TEXT,
                  status TEXT,
                  assigned_to TEXT,
                  created_date TEXT,
                  resolved_date TEXT,
                  sla_response_hours INTEGER,
                  sla_resolution_hours INTEGER,
                  first_response_date TEXT,
                  notes TEXT)''')
    
    # SLA definitions table
    c.execute('''CREATE TABLE IF NOT EXISTS sla_definitions
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  priority TEXT UNIQUE,
                  response_hours INTEGER,
                  resolution_hours INTEGER)''')
    
    # IT staff table
    c.execute('''CREATE TABLE IF NOT EXISTS it_staff
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT UNIQUE,
                  email TEXT,
                  role TEXT,
                  active INTEGER DEFAULT 1)''')
    
    # Insert default SLA definitions if not exists
    default_slas = [
        ('Critical', 1, 4),
        ('High', 4, 24),
        ('Medium', 8, 72),
        ('Low', 24, 168)
    ]
    
    for priority, response, resolution in default_slas:
        c.execute('''INSERT OR IGNORE INTO sla_definitions (priority, response_hours, resolution_hours)
                     VALUES (?, ?, ?)''', (priority, response, resolution))
    
    # Insert default IT staff if not exists
    default_staff = [
        ('John Smith', 'john.smith@company.com', 'Senior Engineer'),
        ('Sarah Johnson', 'sarah.johnson@company.com', 'Support Specialist'),
        ('Mike Davis', 'mike.davis@company.com', 'Network Admin'),
        ('Emily Brown', 'emily.brown@company.com', 'Help Desk')
    ]
    
    for name, email, role in default_staff:
        c.execute('''INSERT OR IGNORE INTO it_staff (name, email, role)
                     VALUES (?, ?, ?)''', (name, email, role))
    
    conn.commit()
    conn.close()

# Generate ticket ID
def generate_ticket_id():
    conn = sqlite3.connect('it_tickets.db')
    c = conn.cursor()
    c.execute('SELECT COUNT(*) FROM tickets')
    count = c.fetchone()[0]
    conn.close()
    return f"TKT-{datetime.now().strftime('%Y%m')}-{count + 1:04d}"

# Get SLA hours for priority
def get_sla_hours(priority):
    conn = sqlite3.connect('it_tickets.db')
    c = conn.cursor()
    c.execute('SELECT response_hours, resolution_hours FROM sla_definitions WHERE priority = ?', (priority,))
    result = c.fetchone()
    conn.close()
    return result if result else (24, 168)

# Calculate SLA status
def calculate_sla_status(created_date, resolved_date, first_response_date, sla_response_hours, sla_resolution_hours, status):
    created = datetime.fromisoformat(created_date)
    now = datetime.now()
    
    # Response SLA
    response_deadline = created + timedelta(hours=sla_response_hours)
    if first_response_date:
        first_response = datetime.fromisoformat(first_response_date)
        response_met = first_response <= response_deadline
        response_status = "Met" if response_met else "Breached"
    else:
        if now > response_deadline:
            response_status = "Breached"
        elif now > response_deadline - timedelta(hours=sla_response_hours * 0.2):
            response_status = "Warning"
        else:
            response_status = "On Track"
    
    # Resolution SLA
    resolution_deadline = created + timedelta(hours=sla_resolution_hours)
    if status in ['Resolved', 'Closed'] and resolved_date:
        resolved = datetime.fromisoformat(resolved_date)
        resolution_met = resolved <= resolution_deadline
        resolution_status = "Met" if resolution_met else "Breached"
    else:
        if now > resolution_deadline:
            resolution_status = "Breached"
        elif now > resolution_deadline - timedelta(hours=sla_resolution_hours * 0.2):
            resolution_status = "Warning"
        else:
            resolution_status = "On Track"
    
    return response_status, resolution_status, response_deadline, resolution_deadline

# Get all tickets
def get_all_tickets():
    conn = sqlite3.connect('it_tickets.db')
    df = pd.read_sql_query('SELECT * FROM tickets ORDER BY created_date DESC', conn)
    conn.close()
    return df

# Get IT staff
def get_it_staff():
    conn = sqlite3.connect('it_tickets.db')
    c = conn.cursor()
    c.execute('SELECT name FROM it_staff WHERE active = 1 ORDER BY name')
    staff = [row[0] for row in c.fetchall()]
    conn.close()
    return staff

# Dashboard
def show_dashboard():
    st.title("🎫 IT Ticket Management System")
    st.markdown("### Dashboard Overview")
    
    df = get_all_tickets()
    
    if df.empty:
        st.info("No tickets in the system yet. Create your first ticket using the 'New Ticket' tab.")
        return
    
    # Calculate metrics
    total_tickets = len(df)
    open_tickets = len(df[df['status'].isin(['New', 'In Progress', 'Pending'])])
    resolved_tickets = len(df[df['status'] == 'Resolved'])
    closed_tickets = len(df[df['status'] == 'Closed'])
    
    # SLA metrics
    sla_breaches = 0
    sla_warnings = 0
    
    for _, row in df.iterrows():
        if row['status'] not in ['Resolved', 'Closed']:
            response_status, resolution_status, _, _ = calculate_sla_status(
                row['created_date'], row['resolved_date'], row['first_response_date'],
                row['sla_response_hours'], row['sla_resolution_hours'], row['status']
            )
            if response_status == "Breached" or resolution_status == "Breached":
                sla_breaches += 1
            elif response_status == "Warning" or resolution_status == "Warning":
                sla_warnings += 1
    
    # Metrics row
    col1, col2, col3, col4, col5, col6 = st.columns(6)
    
    with col1:
        st.metric("Total Tickets", total_tickets)
    with col2:
        st.metric("Open", open_tickets, delta=None if open_tickets == 0 else f"{open_tickets}")
    with col3:
        st.metric("Resolved", resolved_tickets)
    with col4:
        st.metric("Closed", closed_tickets)
    with col5:
        st.metric("SLA Breaches", sla_breaches, delta=f"-{sla_breaches}" if sla_breaches > 0 else None, delta_color="inverse")
    with col6:
        st.metric("SLA Warnings", sla_warnings, delta=f"⚠️ {sla_warnings}" if sla_warnings > 0 else None, delta_color="off")
    
    st.markdown("---")
    
    # Charts
    col1, col2 = st.columns(2)
    
    with col1:
        # Status distribution
        status_counts = df['status'].value_counts()
        fig_status = px.pie(
            values=status_counts.values,
            names=status_counts.index,
            title="Tickets by Status",
            color_discrete_sequence=px.colors.qualitative.Set3
        )
        fig_status.update_traces(textposition='inside', textinfo='percent+label')
        st.plotly_chart(fig_status, use_container_width=True)
    
    with col2:
        # Priority distribution
        priority_counts = df['priority'].value_counts()
        colors = {'Critical': '#dc3545', 'High': '#fd7e14', 'Medium': '#ffc107', 'Low': '#28a745'}
        priority_colors = [colors.get(p, '#6c757d') for p in priority_counts.index]
        
        fig_priority = px.bar(
            x=priority_counts.index,
            y=priority_counts.values,
            title="Tickets by Priority",
            labels={'x': 'Priority', 'y': 'Count'},
            color=priority_counts.index,
            color_discrete_map=colors
        )
        st.plotly_chart(fig_priority, use_container_width=True)
    
    col3, col4 = st.columns(2)
    
    with col3:
        # Category distribution
        category_counts = df['category'].value_counts().head(10)
        fig_category = px.bar(
            x=category_counts.values,
            y=category_counts.index,
            orientation='h',
            title="Top 10 Categories",
            labels={'x': 'Count', 'y': 'Category'}
        )
        st.plotly_chart(fig_category, use_container_width=True)
    
    with col4:
        # Assigned to
        assigned_counts = df['assigned_to'].value_counts()
        fig_assigned = px.bar(
            x=assigned_counts.index,
            y=assigned_counts.values,
            title="Tickets by Assignee",
            labels={'x': 'Staff Member', 'y': 'Count'}
        )
        st.plotly_chart(fig_assigned, use_container_width=True)
    
    # Recent tickets with SLA status
    st.markdown("### Recent Tickets")
    
    recent_df = df.head(10).copy()
    
    # Add SLA status columns
    response_statuses = []
    resolution_statuses = []
    
    for _, row in recent_df.iterrows():
        response_status, resolution_status, _, _ = calculate_sla_status(
            row['created_date'], row['resolved_date'], row['first_response_date'],
            row['sla_response_hours'], row['sla_resolution_hours'], row['status']
        )
        response_statuses.append(response_status)
        resolution_statuses.append(resolution_status)
    
    recent_df['Response SLA'] = response_statuses
    recent_df['Resolution SLA'] = resolution_statuses
    
    display_columns = ['ticket_id', 'customer_name', 'title', 'priority', 'status', 
                      'assigned_to', 'created_date', 'Response SLA', 'Resolution SLA']
    
    st.dataframe(
        recent_df[display_columns],
        use_container_width=True,
        hide_index=True
    )

# New Ticket Form
def show_new_ticket():
    st.title("📝 Create New Ticket")
    
    with st.form("new_ticket_form"):
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("Customer Information")
            customer_name = st.text_input("Customer Name *", placeholder="John Doe")
            customer_email = st.text_input("Customer Email *", placeholder="john.doe@company.com")
            customer_company = st.text_input("Company", placeholder="ABC Corporation")
        
        with col2:
            st.subheader("Ticket Details")
            category = st.selectbox(
                "Category *",
                ["Hardware", "Software", "Network", "Email", "Access/Permissions", 
                 "Printer", "Phone/Mobile", "Account", "Application", "Other"]
            )
            priority = st.selectbox(
                "Priority *",
                ["Low", "Medium", "High", "Critical"],
                help="Critical: 1hr response/4hr resolution | High: 4hr/24hr | Medium: 8hr/72hr | Low: 24hr/168hr"
            )
            assigned_to = st.selectbox("Assign To", ["Unassigned"] + get_it_staff())
        
        st.subheader("Issue Description")
        title = st.text_input("Title *", placeholder="Brief description of the issue")
        description = st.text_area(
            "Detailed Description *",
            placeholder="Please provide detailed information about the issue...",
            height=150
        )
        
        submitted = st.form_submit_button("🎫 Create Ticket", use_container_width=True)
        
        if submitted:
            if not all([customer_name, customer_email, title, description]):
                st.error("Please fill in all required fields marked with *")
            else:
                ticket_id = generate_ticket_id()
                response_hours, resolution_hours = get_sla_hours(priority)
                created_date = datetime.now().isoformat()
                
                conn = sqlite3.connect('it_tickets.db')
                c = conn.cursor()
                c.execute('''INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                         (ticket_id, customer_name, customer_email, customer_company, title, description,
                          category, priority, "New", assigned_to if assigned_to != "Unassigned" else "",
                          created_date, None, response_hours, resolution_hours, None, ""))
                conn.commit()
                conn.close()
                
                st.success(f"✅ Ticket {ticket_id} created successfully!")
                st.balloons()
                
                # Show ticket details
                st.info(f"""
                **Ticket ID:** {ticket_id}  
                **Customer:** {customer_name}  
                **Priority:** {priority}  
                **SLA Response Time:** {response_hours} hours  
                **SLA Resolution Time:** {resolution_hours} hours
                """)

# View All Tickets
def show_all_tickets():
    st.title("📋 All Tickets")
    
    df = get_all_tickets()
    
    if df.empty:
        st.info("No tickets in the system yet.")
        return
    
    # Filters
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        status_filter = st.multiselect(
            "Status",
            options=df['status'].unique(),
            default=df['status'].unique()
        )
    
    with col2:
        priority_filter = st.multiselect(
            "Priority",
            options=df['priority'].unique(),
            default=df['priority'].unique()
        )
    
    with col3:
        category_filter = st.multiselect(
            "Category",
            options=df['category'].unique(),
            default=df['category'].unique()
        )
    
    with col4:
        assignee_filter = st.multiselect(
            "Assignee",
            options=df['assigned_to'].unique()
        )
    
    # Apply filters
    filtered_df = df[
        (df['status'].isin(status_filter)) &
        (df['priority'].isin(priority_filter)) &
        (df['category'].isin(category_filter))
    ]
    
    if assignee_filter:
        filtered_df = filtered_df[filtered_df['assigned_to'].isin(assignee_filter)]
    
    # Search
    search = st.text_input("🔍 Search tickets", placeholder="Search by ticket ID, customer name, or title...")
    if search:
        filtered_df = filtered_df[
            filtered_df['ticket_id'].str.contains(search, case=False) |
            filtered_df['customer_name'].str.contains(search, case=False) |
            filtered_df['title'].str.contains(search, case=False)
        ]
    
    st.markdown(f"### Showing {len(filtered_df)} tickets")
    
    # Add SLA status
    response_statuses = []
    resolution_statuses = []
    
    for _, row in filtered_df.iterrows():
        response_status, resolution_status, _, _ = calculate_sla_status(
            row['created_date'], row['resolved_date'], row['first_response_date'],
            row['sla_response_hours'], row['sla_resolution_hours'], row['status']
        )
        response_statuses.append(response_status)
        resolution_statuses.append(resolution_status)
    
    filtered_df['Response SLA'] = response_statuses
    filtered_df['Resolution SLA'] = resolution_statuses
    
    # Display tickets
    for _, ticket in filtered_df.iterrows():
        with st.expander(f"🎫 {ticket['ticket_id']} - {ticket['title']} [{ticket['priority']}]"):
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.markdown(f"**Customer:** {ticket['customer_name']}")
                st.markdown(f"**Email:** {ticket['customer_email']}")
                if ticket['customer_company']:
                    st.markdown(f"**Company:** {ticket['customer_company']}")
                st.markdown(f"**Category:** {ticket['category']}")
            
            with col2:
                st.markdown(f"**Status:** {ticket['status']}")
                st.markdown(f"**Priority:** {ticket['priority']}")
                st.markdown(f"**Assigned To:** {ticket['assigned_to'] or 'Unassigned'}")
                st.markdown(f"**Created:** {datetime.fromisoformat(ticket['created_date']).strftime('%Y-%m-%d %H:%M')}")
            
            with col3:
                response_sla = ticket['Response SLA']
                resolution_sla = ticket['Resolution SLA']
                
                # Response SLA badge
                if response_sla == "Breached":
                    st.markdown("🔴 **Response SLA:** Breached")
                elif response_sla == "Warning":
                    st.markdown("🟡 **Response SLA:** Warning")
                else:
                    st.markdown("🟢 **Response SLA:** " + response_sla)
                
                # Resolution SLA badge
                if resolution_sla == "Breached":
                    st.markdown("🔴 **Resolution SLA:** Breached")
                elif resolution_sla == "Warning":
                    st.markdown("🟡 **Resolution SLA:** Warning")
                else:
                    st.markdown("🟢 **Resolution SLA:** " + resolution_sla)
                
                if ticket['resolved_date']:
                    st.markdown(f"**Resolved:** {datetime.fromisoformat(ticket['resolved_date']).strftime('%Y-%m-%d %H:%M')}")
            
            st.markdown("**Description:**")
            st.write(ticket['description'])
            
            if ticket['notes']:
                st.markdown("**Notes:**")
                st.write(ticket['notes'])
            
            # Update section
            st.markdown("---")
            with st.form(f"update_form_{ticket['ticket_id']}"):
                col1, col2, col3 = st.columns(3)
                
                with col1:
                    new_status = st.selectbox(
                        "Update Status",
                        ["New", "In Progress", "Pending", "Resolved", "Closed"],
                        index=["New", "In Progress", "Pending", "Resolved", "Closed"].index(ticket['status'])
                    )
                
                with col2:
                    new_assigned = st.selectbox(
                        "Reassign To",
                        ["Unassigned"] + get_it_staff(),
                        index=0 if not ticket['assigned_to'] else (
                            (["Unassigned"] + get_it_staff()).index(ticket['assigned_to']) 
                            if ticket['assigned_to'] in get_it_staff() else 0
                        )
                    )
                
                with col3:
                    mark_response = st.checkbox("Mark First Response", value=bool(ticket['first_response_date']))
                
                new_notes = st.text_area("Add Notes", value=ticket['notes'] or "")
                
                if st.form_submit_button("💾 Update Ticket"):
                    conn = sqlite3.connect('it_tickets.db')
                    c = conn.cursor()
                    
                    resolved_date = ticket['resolved_date']
                    if new_status in ['Resolved', 'Closed'] and not resolved_date:
                        resolved_date = datetime.now().isoformat()
                    
                    first_response_date = ticket['first_response_date']
                    if mark_response and not first_response_date:
                        first_response_date = datetime.now().isoformat()
                    
                    c.execute('''UPDATE tickets SET status = ?, assigned_to = ?, resolved_date = ?, 
                                first_response_date = ?, notes = ? WHERE ticket_id = ?''',
                             (new_status, new_assigned if new_assigned != "Unassigned" else "",
                              resolved_date, first_response_date, new_notes, ticket['ticket_id']))
                    conn.commit()
                    conn.close()
                    
                    st.success("Ticket updated successfully!")
                    st.rerun()

# SLA Management
def show_sla_management():
    st.title("⏱️ SLA Management")
    
    st.markdown("### Current SLA Definitions")
    st.info("SLA times are in hours. Response time is for first contact, resolution time is for fixing the issue.")
    
    conn = sqlite3.connect('it_tickets.db')
    sla_df = pd.read_sql_query('SELECT * FROM sla_definitions ORDER BY response_hours', conn)
    conn.close()
    
    # Display current SLAs
    for _, sla in sla_df.iterrows():
        with st.expander(f"📊 {sla['priority']} Priority SLA"):
            col1, col2 = st.columns(2)
            
            with col1:
                st.metric("Response Time", f"{sla['response_hours']} hours")
            with col2:
                st.metric("Resolution Time", f"{sla['resolution_hours']} hours")
            
            with st.form(f"sla_form_{sla['priority']}"):
                col1, col2 = st.columns(2)
                
                with col1:
                    new_response = st.number_input(
                        "Response Hours",
                        min_value=1,
                        value=int(sla['response_hours'])
                    )
                
                with col2:
                    new_resolution = st.number_input(
                        "Resolution Hours",
                        min_value=1,
                        value=int(sla['resolution_hours'])
                    )
                
                if st.form_submit_button("💾 Update SLA"):
                    conn = sqlite3.connect('it_tickets.db')
                    c = conn.cursor()
                    c.execute('''UPDATE sla_definitions SET response_hours = ?, resolution_hours = ? 
                                WHERE priority = ?''', (new_response, new_resolution, sla['priority']))
                    conn.commit()
                    conn.close()
                    st.success(f"SLA for {sla['priority']} priority updated!")
                    st.rerun()
    
    # IT Staff Management
    st.markdown("---")
    st.markdown("### IT Staff Management")
    
    staff_df = pd.read_sql_query('SELECT * FROM it_staff ORDER BY name', sqlite3.connect('it_tickets.db'))
    
    st.dataframe(
        staff_df[['name', 'email', 'role', 'active']],
        use_container_width=True,
        hide_index=True
    )
    
    with st.expander("➕ Add New Staff Member"):
        with st.form("new_staff_form"):
            col1, col2 = st.columns(2)
            
            with col1:
                staff_name = st.text_input("Name")
                staff_email = st.text_input("Email")
            
            with col2:
                staff_role = st.text_input("Role")
                staff_active = st.checkbox("Active", value=True)
            
            if st.form_submit_button("Add Staff Member"):
                if staff_name and staff_email:
                    conn = sqlite3.connect('it_tickets.db')
                    c = conn.cursor()
                    try:
                        c.execute('''INSERT INTO it_staff (name, email, role, active) VALUES (?, ?, ?, ?)''',
                                 (staff_name, staff_email, staff_role, 1 if staff_active else 0))
                        conn.commit()
                        st.success(f"Staff member {staff_name} added!")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error("Staff member already exists!")
                    finally:
                        conn.close()
                else:
                    st.error("Please provide name and email")

# Reports
def show_reports():
    st.title("📊 Reports & Analytics")
    
    df = get_all_tickets()
    
    if df.empty:
        st.info("No data available for reports yet.")
        return
    
    # Date range filter
    col1, col2 = st.columns(2)
    with col1:
        start_date = st.date_input(
            "Start Date",
            value=datetime.now() - timedelta(days=30)
        )
    with col2:
        end_date = st.date_input(
            "End Date",
            value=datetime.now()
        )
    
    # Filter by date
    df['created_date_only'] = pd.to_datetime(df['created_date']).dt.date
    filtered_df = df[
        (df['created_date_only'] >= start_date) &
        (df['created_date_only'] <= end_date)
    ]
    
    if filtered_df.empty:
        st.warning("No tickets found in the selected date range.")
        return
    
    # Summary metrics
    st.markdown("### Summary Metrics")
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric("Total Tickets", len(filtered_df))
    
    with col2:
        resolved_count = len(filtered_df[filtered_df['status'].isin(['Resolved', 'Closed'])])
        resolution_rate = (resolved_count / len(filtered_df) * 100) if len(filtered_df) > 0 else 0
        st.metric("Resolved", resolved_count, f"{resolution_rate:.1f}%")
    
    with col3:
        # Calculate average resolution time
        resolved_tickets = filtered_df[filtered_df['resolved_date'].notna()].copy()
        if not resolved_tickets.empty:
            resolved_tickets['resolution_time'] = (
                pd.to_datetime(resolved_tickets['resolved_date']) - 
                pd.to_datetime(resolved_tickets['created_date'])
            ).dt.total_seconds() / 3600
            avg_resolution = resolved_tickets['resolution_time'].mean()
            st.metric("Avg Resolution Time", f"{avg_resolution:.1f}h")
        else:
            st.metric("Avg Resolution Time", "N/A")
    
    with col4:
        # SLA compliance
        sla_met_count = 0
        total_resolved = len(resolved_tickets) if not resolved_tickets.empty else 0
        
        for _, row in resolved_tickets.iterrows():
            response_status, resolution_status, _, _ = calculate_sla_status(
                row['created_date'], row['resolved_date'], row['first_response_date'],
                row['sla_response_hours'], row['sla_resolution_hours'], row['status']
            )
            if response_status == "Met" and resolution_status == "Met":
                sla_met_count += 1
        
        sla_compliance = (sla_met_count / total_resolved * 100) if total_resolved > 0 else 0
        st.metric("SLA Compliance", f"{sla_compliance:.1f}%")
    
    # Trend chart
    st.markdown("### Ticket Trends")
    daily_counts = filtered_df.groupby('created_date_only').size().reset_index(name='count')
    fig_trend = px.line(
        daily_counts,
        x='created_date_only',
        y='count',
        title="Daily Ticket Volume",
        labels={'created_date_only': 'Date', 'count': 'Number of Tickets'}
    )
    st.plotly_chart(fig_trend, use_container_width=True)
    
    # Performance by assignee
    st.markdown("### Performance by Assignee")
    
    assignee_stats = []
    for assignee in filtered_df['assigned_to'].unique():
        if not assignee:
            continue
        
        assignee_tickets = filtered_df[filtered_df['assigned_to'] == assignee]
        total = len(assignee_tickets)
        resolved = len(assignee_tickets[assignee_tickets['status'].isin(['Resolved', 'Closed'])])
        
        resolved_with_date = assignee_tickets[assignee_tickets['resolved_date'].notna()].copy()
        if not resolved_with_date.empty:
            resolved_with_date['resolution_time'] = (
                pd.to_datetime(resolved_with_date['resolved_date']) - 
                pd.to_datetime(resolved_with_date['created_date'])
            ).dt.total_seconds() / 3600
            avg_time = resolved_with_date['resolution_time'].mean()
        else:
            avg_time = 0
        
        assignee_stats.append({
            'Assignee': assignee,
            'Total Tickets': total,
            'Resolved': resolved,
            'Resolution Rate': f"{(resolved/total*100):.1f}%" if total > 0 else "0%",
            'Avg Resolution Time (hrs)': f"{avg_time:.1f}"
        })
    
    if assignee_stats:
        st.dataframe(pd.DataFrame(assignee_stats), use_container_width=True, hide_index=True)
    
    # Export
    st.markdown("---")
    st.markdown("### Export Data")
    
    csv = filtered_df.to_csv(index=False)
    st.download_button(
        label="📥 Download Report as CSV",
        data=csv,
        file_name=f"ticket_report_{start_date}_{end_date}.csv",
        mime="text/csv"
    )

# Main app
def main():
    init_db()
    
    # Sidebar
    with st.sidebar:
        st.image("https://img.icons8.com/color/96/000000/ticket.png", width=80)
        st.title("IT Ticket System")
        st.markdown("---")
        
        page = st.radio(
            "Navigation",
            ["🏠 Dashboard", "📝 New Ticket", "📋 All Tickets", "⏱️ SLA Management", "📊 Reports"],
            label_visibility="collapsed"
        )
        
        st.markdown("---")
        st.markdown("### Quick Stats")
        
        df = get_all_tickets()
        if not df.empty:
            open_count = len(df[df['status'].isin(['New', 'In Progress', 'Pending'])])
            st.metric("Open Tickets", open_count)
            
            critical_count = len(df[(df['priority'] == 'Critical') & (df['status'] != 'Closed')])
            if critical_count > 0:
                st.error(f"🔴 {critical_count} Critical tickets!")
        
        st.markdown("---")
        st.caption("IT Ticket Management System v1.0")
    
    # Route to pages
    if page == "🏠 Dashboard":
        show_dashboard()
    elif page == "📝 New Ticket":
        show_new_ticket()
    elif page == "📋 All Tickets":
        show_all_tickets()
    elif page == "⏱️ SLA Management":
        show_sla_management()
    elif page == "📊 Reports":
        show_reports()

if __name__ == "__main__":
    main()
