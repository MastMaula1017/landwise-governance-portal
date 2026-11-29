from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.generic import View, TemplateView
from django.utils.decorators import method_decorator

from .forms import UserRegistrationForm, UserLoginForm, UserProfileUpdateForm
from .models import Profile
from django.contrib.auth.models import User
from repository.models import Document, DocumentActivityLog
from collaboration.models import Comment


class RegisterView(View):
    template_name = 'accounts/register.html'

    def get(self, request):
        if request.user.is_authenticated:
            return redirect('accounts:dashboard')
        form = UserRegistrationForm()
        return render(request, self.template_name, {'form': form})

    def post(self, request):
        if request.user.is_authenticated:
            return redirect('accounts:dashboard')
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"Welcome to LANDWISE, {user.first_name or user.username}! Your account has been registered as {user.profile.get_role_display()}.")
            return redirect('accounts:dashboard')
        else:
            messages.error(request, "Please correct the errors below to register your account.")
        return render(request, self.template_name, {'form': form})


class LoginView(View):
    template_name = 'accounts/login.html'

    def get(self, request):
        if request.user.is_authenticated:
            return redirect('accounts:dashboard')
        form = UserLoginForm()
        return render(request, self.template_name, {'form': form})

    def post(self, request):
        if request.user.is_authenticated:
            return redirect('accounts:dashboard')
        form = UserLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_full_name() or user.username}!")
            next_url = request.GET.get('next') or 'accounts:dashboard'
            return redirect(next_url)
        else:
            messages.error(request, "Invalid username or password. Please try again.")
        return render(request, self.template_name, {'form': form})


class LogoutView(View):
    def get(self, request):
        logout(request)
        messages.info(request, "You have been securely signed out of LANDWISE.")
        return redirect('core:index')

    def post(self, request):
        logout(request)
        messages.info(request, "You have been securely signed out of LANDWISE.")
        return redirect('core:index')


@method_decorator(login_required, name='dispatch')
class DashboardView(TemplateView):
    template_name = 'accounts/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        profile = getattr(user, 'profile', None)
        context['profile'] = profile
        context['role'] = profile.role if profile else 'public'

        # Live Real-Time Data from DB
        pending_count = Document.objects.filter(status=Document.STATUS_PENDING).count()
        my_docs = Document.objects.filter(uploaded_by=user).order_by('-created_at')
        my_approved = my_docs.filter(status=Document.STATUS_APPROVED).count()
        my_pending = my_docs.filter(status=Document.STATUS_PENDING).count()
        total_downloads = DocumentActivityLog.objects.filter(
            document__uploaded_by=user,
            action=DocumentActivityLog.ACTION_DOWNLOAD,
        ).count()

        # Role-Aware Metrics & Feeds
        if profile and profile.is_platform_admin:
            researchers_count = Profile.objects.filter(role=Profile.ROLE_RESEARCHER).count()
            approved_count = Document.objects.filter(status=Document.STATUS_APPROVED).count()
            context['role_title'] = "Platform Administration & Governance Oversight"
            context['metrics'] = [
                {'label': 'Pending Document Approvals', 'value': str(pending_count), 'icon': 'shield-check', 'change': 'Action required' if pending_count else 'Queue clear'},
                {'label': 'Registered Researchers', 'value': str(researchers_count), 'icon': 'mortarboard', 'change': 'Active scholars'},
                {'label': 'Approved Repository Papers', 'value': str(approved_count), 'icon': 'file-earmark-ruled', 'change': 'Published assets'},
                {'label': 'Total Platform Users', 'value': str(User.objects.count()), 'icon': 'chat-dots', 'change': 'All accounts'},
            ]
            context['table_title'] = "National Document Approvals Queue"
            context['table_documents'] = Document.objects.filter(status=Document.STATUS_PENDING).order_by('-created_at')[:8]

        elif profile and profile.is_researcher:
            context['role_title'] = "Researcher Workspace & Submissions Console"
            context['metrics'] = [
                {'label': 'My Published Papers', 'value': str(my_approved), 'icon': 'journal-check', 'change': 'Peer-reviewed'},
                {'label': 'In Review / Pending', 'value': str(my_pending), 'icon': 'hourglass-split', 'change': 'Pending review'},
                {'label': 'Total Paper Downloads', 'value': f"{total_downloads:,}", 'icon': 'download', 'change': 'Verified citations'},
                {'label': 'Total Submissions', 'value': str(my_docs.count()), 'icon': 'quote', 'change': 'Research output'},
            ]
            context['table_title'] = "My Research Papers & Submissions"
            context['table_documents'] = my_docs[:8]

        elif profile and profile.is_government_official:
            approved_qs = Document.objects.filter(status=Document.STATUS_APPROVED)
            pending_qs = Document.objects.filter(status=Document.STATUS_PENDING).order_by('-created_at')
            regions_count = approved_qs.exclude(geography_region='').values('geography_region').distinct().count()
            comments_count = Comment.objects.filter(is_active=True).count()
            context['role_title'] = "Government Official & Policy Advisory Hub"
            context['metrics'] = [
                {
                    'label': 'Pending Official Review',
                    'value': str(pending_count),
                    'icon': 'hourglass-split',
                    'change': 'Awaiting approval' if pending_count else 'All reviewed',
                },
                {
                    'label': 'Approved Policy Papers',
                    'value': str(approved_qs.count()),
                    'icon': 'bank',
                    'change': 'Published in repository',
                },
                {
                    'label': 'Mapped Regions',
                    'value': str(regions_count),
                    'icon': 'geo-alt',
                    'change': 'Active coverage',
                },
                {
                    'label': 'Collaboration Threads',
                    'value': str(comments_count),
                    'icon': 'people',
                    'change': 'Active discussions',
                },
            ]
            if pending_count > 0:
                context['table_title'] = "Researcher Submissions Awaiting Official Approval"
                context['table_documents'] = pending_qs[:8]
            else:
                context['table_title'] = "Approved State Policy Briefs & Research"
                context['table_documents'] = approved_qs.order_by('-created_at')[:8]

        else:
            context['role_title'] = "Researcher Workspace & Submissions Console"
            context['metrics'] = [
                {'label': 'My Published Papers', 'value': str(my_approved), 'icon': 'journal-check', 'change': 'Peer-reviewed'},
                {'label': 'In Review / Pending', 'value': str(my_pending), 'icon': 'hourglass-split', 'change': 'Pending official review'},
                {'label': 'Total Paper Downloads', 'value': f"{total_downloads:,}", 'icon': 'download', 'change': 'Verified downloads'},
                {'label': 'Total Submissions', 'value': str(my_docs.count()), 'icon': 'quote', 'change': 'Research output'},
            ]
            context['table_title'] = "My Research Papers & Submissions"
            context['table_documents'] = my_docs[:8]

        return context


@method_decorator(login_required, name='dispatch')
class ProfileView(View):
    template_name = 'accounts/profile.html'

    def get(self, request):
        form = UserProfileUpdateForm(instance=request.user.profile)
        return render(request, self.template_name, {'form': form})

    def post(self, request):
        form = UserProfileUpdateForm(request.POST, request.FILES, instance=request.user.profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile details have been successfully updated.")
            return redirect('accounts:profile')
        else:
            messages.error(request, "Please check the form for errors.")
        return render(request, self.template_name, {'form': form})
