import csv
import json
from django.shortcuts import render
from django.views.generic import TemplateView, View
from django.http import JsonResponse, HttpResponse
from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth
from repository.models import Document, Category, DocumentActivityLog
from django.contrib.auth.models import User


class AnalyticsDashboardView(TemplateView):
    template_name = 'analytics/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # 1. Live National Evidence Metrics
        approved_docs = Document.objects.filter(status=Document.STATUS_APPROVED)
        total_docs = approved_docs.count()
        total_views = approved_docs.aggregate(total=Sum('views'))['total'] or 0
        total_downloads = DocumentActivityLog.objects.filter(
            action=DocumentActivityLog.ACTION_DOWNLOAD
        ).count()
        total_users = User.objects.count()
        active_regions = approved_docs.exclude(geography_region='').values('geography_region').distinct().count()

        context['kpis'] = {
            'total_documents': total_docs,
            'indexed_in_db': total_docs,
            'total_views': total_views,
            'total_downloads': total_downloads,
            'registered_scholars': total_users,
            'active_states': active_regions,
        }

        # 2. Domain Distribution Data for Chart 1 (Doughnut)
        domain_labels = []
        domain_counts = []
        domain_colors = ['#1B3A2F', '#1F6B4A', '#388E3C', '#C4A574', '#5C6B62', '#8C6F3B']

        for cat in Category.objects.all():
            domain_labels.append(cat.name)
            domain_counts.append(approved_docs.filter(category=cat).count())

        context['domain_chart_json'] = json.dumps({
            'labels': domain_labels or ['No Categories'],
            'data': domain_counts or [0],
            'colors': domain_colors[:max(1, len(domain_labels))],
        })

        # 3. State & Regional Distribution for Chart 2 (Bar Chart)
        region_rows = (
            approved_docs.exclude(geography_region='')
            .values('geography_region')
            .annotate(total=Count('id'))
            .order_by('-total')[:8]
        )
        state_labels = [r['geography_region'] for r in region_rows]
        state_counts = [r['total'] for r in region_rows]
        context['state_chart_json'] = json.dumps({
            'labels': state_labels or ['No Regions Yet'],
            'data': state_counts or [0],
        })

        # 3b. Geospatial Research Hubs for Leaflet.js Cadastral Map (Live DB Counts)
        geo_hubs_meta = [
            ('New Delhi', 28.6139, 77.2090, 'National Cadastral Policy & Digital Titling', 'NITI Aayog / MoRD'),
            ('Maharashtra', 19.7515, 75.7139, 'Agrarian Distress, Groundwater Tenancy & Bhoomi Digitization', 'Pune Land Registry Archive'),
            ('Odisha', 20.9517, 85.0985, 'Forest Rights Act (FRA) & Community Forest Resource Titling', 'Bhubaneswar Tribal Research Institute'),
            ('Karnataka', 15.3173, 75.7139, 'Bhoomi Real-Time RTC & Urban Encroachment Monitoring', 'Bengaluru Land Records Directorate'),
            ('Rajasthan', 27.0238, 74.2179, 'Arid Commons, Pastoral Grazing Rights & Solar Park Land Acquisition', 'Jaipur Revenue Training Institute'),
            ('Madhya Pradesh', 22.9734, 78.6569, 'SVAMITVA Drone Cadastral Mapping & Abadi Titling', 'Bhopal Land Survey Academy'),
            ('Gujarat', 22.2587, 71.1924, 'Industrial Land Pooling, Town Planning Schemes & Coastal Commons', 'Gandhinagar Urban Development Dept'),
            ('Tamil Nadu', 11.1271, 78.6569, 'Temple Lands Management, Wetland Protection & Irrigation Tenancy', 'Chennai Survey & Land Records'),
            ('Kerala', 10.8505, 76.2711, 'Land Reform Legacies, Eco-sensitive Zone Titling & Wetland Conservation', 'Thiruvananthapuram Institute of Land Management'),
            ('Assam', 26.2006, 92.9376, 'Customary Land Tenures, Sixth Schedule Councils & Tea Estate Leases', 'Guwahati Land Governance Centre'),
        ]
        geo_hubs = [
            {
                'state': state,
                'lat': lat,
                'lng': lng,
                'count': approved_docs.filter(geography_region__icontains=state).count(),
                'focus': focus,
                'hub': hub,
            }
            for state, lat, lng, focus, hub in geo_hubs_meta
        ]
        context['geo_markers_json'] = json.dumps(geo_hubs)

        # 4. Ingestion / Publication Timeline for Chart 3 (Line Chart)
        monthly_rows = (
            approved_docs.annotate(month=TruncMonth('created_at'))
            .values('month')
            .annotate(total=Count('id'))
            .order_by('month')
        )
        timeline_labels = [r['month'].strftime('%b %Y') for r in monthly_rows if r['month']]
        timeline_data = [r['total'] for r in monthly_rows if r['month']]
        context['timeline_chart_json'] = json.dumps({
            'labels': timeline_labels or ['Current'],
            'data': timeline_data or [total_docs],
        })

        # 5. Top 5 Most Downloaded Papers for Chart 4 (Horizontal Bar)
        top_docs = approved_docs.order_by('-downloads', '-views')[:5]
        top_doc_titles = [d.title[:38] + ('...' if len(d.title) > 38 else '') for d in top_docs]
        top_doc_downloads = [d.downloads for d in top_docs]
        context['top_docs_chart_json'] = json.dumps({
            'labels': top_doc_titles or ['No Documents Yet'],
            'data': top_doc_downloads or [0],
        })

        context['top_documents_table'] = top_docs

        return context


class AnalyticsDataApiView(View):
    def get(self, request):
        approved = Document.objects.filter(status=Document.STATUS_APPROVED)
        return JsonResponse({
            'total_approved': approved.count(),
            'total_views': approved.aggregate(s=Sum('views'))['s'] or 0,
            'total_downloads': approved.aggregate(s=Sum('downloads'))['s'] or 0,
            'logged_views': DocumentActivityLog.objects.filter(action=DocumentActivityLog.ACTION_VIEW).count(),
            'logged_downloads': DocumentActivityLog.objects.filter(action=DocumentActivityLog.ACTION_DOWNLOAD).count(),
        })


class AnalyticsCsvExportView(View):
    def get(self, request):
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="landwise_repository_analytics.csv"'
        writer = csv.writer(response)
        writer.writerow(['Title', 'Document Type', 'Category', 'Authors', 'Region', 'Status', 'Views', 'Downloads', 'Created At'])
        for doc in Document.objects.select_related('category').order_by('-views'):
            writer.writerow([
                doc.title,
                doc.get_document_type_display(),
                doc.category.name if doc.category else 'Uncategorized',
                doc.authors,
                doc.geography_region,
                doc.get_status_display(),
                doc.views,
                doc.downloads,
                doc.created_at.strftime('%Y-%m-%d'),
            ])
        return response
